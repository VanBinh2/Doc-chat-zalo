import sqlite3,datetime
from pathlib import Path
with sqlite3.connect(Path(__file__).with_name('history.db')) as db:
 for t,s,r in db.execute('SELECT time,message,result FROM deals ORDER BY time DESC'):
  print(datetime.datetime.fromtimestamp(t),s,r,sep='\n',end='\n\n')
