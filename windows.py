import asyncio,json,time,sqlite3,hashlib
from pathlib import Path
from engine import classify,norm
from groups import select_group
P=Path(__file__).parent
async def main():
 from winrt.windows.ui.notifications.management import UserNotificationListener
 from winrt.windows.ui.notifications import NotificationKinds
 from winotify import Notification
 listener=UserNotificationListener.current
 access=await listener.request_access_async()
 if int(access)!=1: print('Không có quyền đọc thông báo:',access); return
 db=sqlite3.connect(P/'history.db'); db.execute('CREATE TABLE IF NOT EXISTS deals (id TEXT PRIMARY KEY, time REAL, message TEXT, result TEXT)'); db.commit()
 seen=set()
 while True:
  c=json.loads((P/'config.json').read_text(encoding='utf-8'))
  for n in await listener.get_notifications_async(NotificationKinds.TOAST):
   try:
    if 'zalo' not in n.app_info.display_info.display_name.lower(): continue
    b=n.notification.visual.get_binding('ToastGeneric')
    if not b: continue
    parts=[x.text for x in b.get_text_elements()]
    if len(parts)<2: continue
    c=select_group(parts[0],json.loads((P/'config.json').read_text(encoding='utf-8')))
    if c is None: continue
    s=' '.join(parts[1:]); key=hashlib.sha256(norm(s).encode()).hexdigest()
    if key in seen: continue
    seen.add(key)
    if db.execute('SELECT 1 FROM deals WHERE id=? AND time>?',(key,time.time()-3600)).fetchone(): continue
    d=await asyncio.to_thread(classify,s,c)
    if d['match']:
     db.execute('INSERT OR REPLACE INTO deals VALUES (?,?,?,?)',(key,time.time(),c['group']+' | '+s,json.dumps(d,ensure_ascii=False))); db.commit()
     try:
      from firebase_sync import request
      await asyncio.to_thread(request,'/deals',{'message':s,'group':c['group'],'result':d,'time':time.time()})
     except Exception: pass
     Notification(app_id='Smart Voucher AI V5',title='Voucher phù hợp ('+d['mode']+')',msg=(c['group']+' | '+s)[:220]).show()
   except Exception as e: print(type(e).__name__)
  if len(seen)>10000: seen.clear()
  await asyncio.sleep(2)
if __name__=='__main__': asyncio.run(main())
