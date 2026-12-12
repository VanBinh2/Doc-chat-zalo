"""Dịch vụ kiểm tra cập nhật chính thức từ GitHub Releases (có xác minh SHA-256 trước khi chạy)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from app.config.settings import APP_VERSION, GITHUB_REPO_SLUG
from app.models.entities import UpdateReleaseInfo, utc_now_iso
from app.repositories.repositories import SettingsRepository


def parse_semver(version: str) -> tuple[int, int, int, int]:
    """Chuyển chuỗi phiên bản v7.0.1 -> tuple so sánh được (major, minor, patch, stable_flag)."""
    clean = (version or "").strip().lstrip("vV")
    is_prerelease = 0 if "-" in clean else 1
    core = clean.split("-", 1)[0]
    nums = [int(x) for x in re.findall(r"\d+", core)[:3]]
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2], is_prerelease)


def is_newer_version(latest: str, current: str) -> bool:
    return parse_semver(latest) > parse_semver(current)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


class UpdateManagerService:
    """Kiểm tra & tải bản cập nhật chính thức từ GitHub Releases API (không tự chạy tệp chưa xác minh)."""

    def __init__(self, settings_repo: SettingsRepository, data_dir: Path) -> None:
        self.settings_repo = settings_repo
        self.updates_dir = data_dir / "cache" / "updates"
        self.updates_dir.mkdir(parents=True, exist_ok=True)

    def _github_get_json(self, url: str) -> dict[str, Any]:
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"SmartVoucherAI/{APP_VERSION}",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _github_get_text(self, url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": f"SmartVoucherAI/{APP_VERSION}"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read().decode("utf-8", errors="ignore")

    @staticmethod
    def parse_release_payload(release: dict[str, Any], current_version: str = APP_VERSION, sha_map: dict[str, str] | None = None) -> UpdateReleaseInfo:
        tag = str(release.get("tag_name") or "").strip()
        latest_ver = tag.lstrip("vV") or current_version
        assets = release.get("assets") or []

        chosen_asset: dict[str, Any] | None = None
        for ext in (".msix", ".exe", ".zip"):
            for a in assets:
                name = str(a.get("name") or "")
                if name.lower().endswith(ext) and ("windows" in name.lower() or "smartvoucher" in name.lower()):
                    chosen_asset = a
                    break
            if chosen_asset:
                break
        if chosen_asset is None and assets:
            chosen_asset = assets[0]

        asset_name = str(chosen_asset.get("name") or "") if chosen_asset else ""
        asset_url = str(chosen_asset.get("browser_download_url") or "") if chosen_asset else ""
        expected_sha = ""
        if chosen_asset:
            digest = str(chosen_asset.get("digest") or "")
            if digest.lower().startswith("sha256:"):
                expected_sha = digest.split(":", 1)[1].strip().lower()
        if not expected_sha and sha_map and asset_name:
            expected_sha = sha_map.get(asset_name, "").lower()
        if not expected_sha and asset_name:
            # Kiểm tra thêm trong changelog nếu có dòng SHA-256: <64-hex>
            body = str(release.get("body") or "")
            m = re.search(rf"{re.escape(asset_name)}.*?([0-9a-fA-F]{{64}})", body)
            if m:
                expected_sha = m.group(1).lower()

        return UpdateReleaseInfo(
            current_version=current_version,
            latest_version=latest_ver,
            has_update=is_newer_version(latest_ver, current_version),
            tag_name=tag,
            release_name=str(release.get("name") or tag),
            changelog=str(release.get("body") or "Không có mô tả thay đổi."),
            published_at=str(release.get("published_at") or ""),
            asset_name=asset_name,
            asset_url=asset_url,
            expected_sha256=expected_sha,
            html_url=str(release.get("html_url") or ""),
        )

    def check_for_updates(self, repo_slug: str | None = None) -> UpdateReleaseInfo:
        slug = (repo_slug or str(self.settings_repo.get("github_repo") or GITHUB_REPO_SLUG)).strip()
        url = f"https://api.github.com/repos/{slug}/releases/latest"
        try:
            release = self._github_get_json(url)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise RuntimeError(
                    f"Kho '{slug}' hiện chưa có bản Release chính thức nào trên GitHub."
                ) from exc
            raise RuntimeError(f"Lỗi GitHub API (HTTP {exc.code}).") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Không thể kết nối GitHub Releases: {exc.reason}") from exc

        sha_map: dict[str, str] = {}
        for a in release.get("assets") or []:
            aname = str(a.get("name") or "")
            if "sha256" in aname.lower() and aname.lower().endswith(".txt"):
                try:
                    raw_sums = self._github_get_text(str(a.get("browser_download_url") or ""))
                    for line in raw_sums.splitlines():
                        parts = line.strip().split()
                        if len(parts) >= 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
                            sha_map[parts[-1].lstrip("*")] = parts[0].lower()
                except Exception:
                    pass
                break

        info = self.parse_release_payload(release, current_version=APP_VERSION, sha_map=sha_map)
        self.settings_repo.set_many({
            "last_update_check_at": utc_now_iso(),
            "latest_known_version": info.latest_version,
        })
        return info

    def download_and_verify(self, info: UpdateReleaseInfo, manual_expected_sha256: str = "") -> tuple[Path, bool, str]:
        """Tải tệp cài đặt chính thức và kiểm tra SHA-256. Tuyệt đối không thực thi tệp chưa xác minh."""
        if not info.asset_url or not info.asset_name:
            raise RuntimeError("Bản phát hành chưa có tệp đính kèm hợp lệ.")
        if not info.asset_url.startswith("https://github.com/") and not info.asset_url.startswith("https://objects.githubusercontent.com/"):
            raise RuntimeError("Từ chối tải từ nguồn không phải GitHub chính thức.")

        expected = (manual_expected_sha256 or info.expected_sha256 or "").strip().lower()
        target = self.updates_dir / Path(info.asset_name).name
        tmp = target.with_suffix(target.suffix + ".part")

        req = urllib.request.Request(info.asset_url, headers={"User-Agent": f"SmartVoucherAI/{APP_VERSION}"})
        with urllib.request.urlopen(req, timeout=60) as resp, tmp.open("wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
        tmp.replace(target)

        actual = sha256_file(target)
        if not expected:
            return target, False, (
                f"Đã tải {target.name} (SHA-256: {actual}), NHƯNG bản phát hành không công bố checksum. "
                "Ứng dụng từ chối chạy tự động cho tới khi bạn đối chiếu checksum thủ công."
            )
        if actual != expected:
            target.unlink(missing_ok=True)
            raise RuntimeError(
                f"CẢNH BÁO BẢO MẬT: SHA-256 không khớp! Mong đợi {expected}, thực tế {actual}. Đã xóa tệp."
            )

        sig_note = self.check_authenticode_signature(target)
        return target, True, f"Xác minh SHA-256 khớp ({actual}). {sig_note}"

    @staticmethod
    def check_authenticode_signature(file_path: Path) -> str:
        """Kiểm tra chữ ký số Authenticode trên Windows (nếu chạy trên Windows với .exe/.msix)."""
        if os.name != "nt" or file_path.suffix.lower() not in (".exe", ".msix"):
            return "Hãy xác nhận thủ công trước khi mở tệp cài đặt."
        try:
            cmd = [
                "powershell", "-NoProfile", "-Command",
                f"(Get-AuthenticodeSignature -FilePath '{str(file_path)}').Status",
            ]
            out = subprocess.check_output(cmd, text=True, timeout=10).strip()
            return f"Trạng thái chữ ký số Windows: {out or 'Unknown'}."
        except Exception as exc:
            return f"Chưa kiểm tra được chữ ký số ({exc})."
