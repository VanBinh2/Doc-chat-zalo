import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
import json, subprocess,sys,sqlite3
from pathlib import Path
from groups import select_group
from engine import classify
P=Path(__file__).parent
c=json.loads((P/'config.json').read_text(encoding='utf-8')); proc=None
root=tk.Tk();root.title('Smart Voucher AI V5');root.geometry('900x820')
frame=ttk.Frame(root,padding=16);frame.pack(fill='both',expand=True)
fields={}
for key,label in [('needs','Nhu cầu chung'),('keywords','Từ khóa dự phòng (phân cách bằng dấu phẩy)'),('api_key','Gemini API Key (gửi nội dung nhóm đã chọn tới Google)'),('model','Mô hình Gemini'),('daily_limit','Giới hạn AI/ngày (0–100)'),('firebase_project','Firebase Project ID'),('firebase_key','Firebase Web API key'),('firebase_email','Email Firebase'),('firebase_password','Mật khẩu Firebase')]:
 ttk.Label(frame,text=label).pack(anchor='w'); v=tk.StringVar(value=', '.join(c[key]) if isinstance(c[key],list) else str(c[key])); fields[key]=v;ttk.Entry(frame,textvariable=v,show='*' if key in ('api_key','firebase_password') else '').pack(fill='x')
box=tk.Listbox(frame,height=10);box.pack(fill='both',expand=True,pady=8)
def refresh():
 box.delete(0,'end')
 for g in c['groups']:box.insert('end',('✓ ' if g['enabled'] else '– ')+g['name']+' | '+(g.get('needs') or 'Nhu cầu chung'))
def edit(add=False):
 sel=box.curselection(); i=sel[0] if sel else None
 if not add and i is None:return
 g={} if add else c['groups'][i]; n=simpledialog.askstring('Nhóm','Tên chính xác trên tiêu đề thông báo',initialvalue=g.get('name',''))
 if not n or not n.strip():return
 if any(x['name'].casefold()==n.strip().casefold() for j,x in enumerate(c['groups']) if add or j!=i):messagebox.showerror('Lỗi','Nhóm đã tồn tại');return
 needs=simpledialog.askstring('Nhu cầu','Để trống để dùng nhu cầu chung',initialvalue=g.get('needs',''))
 if needs is None:return
 item=dict(name=n.strip(),needs=needs,enabled=g.get('enabled',True))
 if add:c['groups'].append(item)
 else:c['groups'][i]=item
 refresh()
def change(delete=False):
 if not box.curselection():return
 i=box.curselection()[0]
 if delete:c['groups'].pop(i)
 else:c['groups'][i]['enabled']=not c['groups'][i]['enabled']
 refresh()
def save():
 for k,v in fields.items():c[k]=[x.strip() for x in v.get().split(',') if x.strip()] if k=='keywords' else v.get()
 tmp=P/'config.tmp';tmp.write_text(json.dumps(c,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(P/'config.json')
def start():
 global proc
 save()
 if proc and proc.poll() is None:return
 proc=subprocess.Popen([sys.executable,str(P/'windows.py')],cwd=P);status.set('Đã khởi chạy tiến trình; quyền Windows cần được cấp')
def stop():
 global proc
 if proc and proc.poll() is None:proc.terminate()
 status.set('Đã dừng')
def history():
 w=tk.Toplevel(root);w.title('Lịch sử');t=tk.Text(w);t.pack(fill='both',expand=True)
 try:
  with sqlite3.connect(P/'history.db') as db:
   for row in db.execute('SELECT datetime(time,"unixepoch","localtime"),message,result FROM deals ORDER BY time DESC LIMIT 200'):t.insert('end','\n'.join(row)+'\n\n')
 except sqlite3.Error:t.insert('end','Chưa có lịch sử')
def sync(push):
 from firebase_sync import request
 try:
  save()
  if push: request('/settings',{k:c[k] for k in ('groups','needs','keywords')})
  else:
   data=request('/settings')
   if not data: raise ValueError('Chưa có cấu hình trên máy chủ')
   c.update(data);fields['needs'].set(c['needs']);fields['keywords'].set(', '.join(c['keywords']));refresh();save()
  messagebox.showinfo('Đồng bộ','Thành công')
 except Exception as e:messagebox.showerror('Đồng bộ',str(e))
def remote_history():
 from firebase_sync import request
 try: messagebox.showinfo('Lịch sử chung','\n\n'.join(x['message'] for x in request('/deals')) or 'Chưa có voucher')
 except Exception as e:messagebox.showerror('Lỗi',str(e))
def ocr():
 from tkinter import filedialog
 from PIL import Image
 import pytesseract
 path=filedialog.askopenfilename(filetypes=[('Ảnh','*.png *.jpg *.jpeg *.webp')])
 if not path:return
 try:
  save();text=pytesseract.image_to_string(Image.open(path),lang='vie+eng');result=classify(text,c);messagebox.showinfo('OCR',text+'\n\n'+json.dumps(result,ensure_ascii=False))
 except Exception as e:messagebox.showerror('OCR',str(e))
bar=ttk.Frame(root);bar.pack()
for label,fn in [('Đẩy cấu hình',lambda:sync(True)),('Tải cấu hình',lambda:sync(False)),('Lịch sử chung',remote_history),('OCR ảnh',ocr)]:ttk.Button(bar,text=label,command=fn).pack(side='left')
for label,fn in [('Thêm nhóm',lambda:edit(True)),('Sửa',edit),('Bật/tắt',change),('Xóa',lambda:change(True)),('Lưu',save),('Bắt đầu',start),('Dừng',stop),('Lịch sử',history)]:
 ttk.Button(frame,text=label,command=fn).pack(side='left',anchor='n')
status=tk.StringVar(value='Chưa chạy');ttk.Label(root,textvariable=status).pack();refresh();root.protocol('WM_DELETE_WINDOW',lambda:(stop(),root.destroy()));root.mainloop()
