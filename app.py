import os, sqlite3, secrets, hmac
from pathlib import Path
from flask import Flask, request, redirect, url_for, render_template_string, session, abort, send_from_directory
from PIL import Image
import qrcode, io
app=Flask(__name__); app.secret_key=os.environ.get('SECRET_KEY',secrets.token_hex(32)); app.config['MAX_CONTENT_LENGTH']=100*1024*1024
root=Path(os.environ.get('DATA_DIR','data')); root.mkdir(parents=True,exist_ok=True)
def db():
 c=sqlite3.connect(root/'events.db'); c.execute('create table if not exists events(code text primary key,name text)'); c.execute('create table if not exists photos(id text primary key,code text,tag text)'); return c
STYLE='''<meta name="viewport" content="width=device-width,initial-scale=1"><style>*{box-sizing:border-box}body{background:#111019;color:#f8f7ff;font:16px system-ui;margin:0}main{max-width:850px;margin:auto;padding:28px}h1{font-size:38px}a{color:#c4aaff}input,button{padding:13px;border-radius:9px;border:1px solid #555;margin:6px 0;max-width:100%;font:inherit}button{background:#7950e8;color:white;border:0;cursor:pointer}section{background:#211e30;padding:20px;border-radius:16px;margin:16px 0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px}.grid img{width:100%;border-radius:10px}small{color:#bbb}</style>'''
def page(body,**kw):return render_template_string(STYLE+'<main><h1>Foto<span style="color:#a98aff">Laku</span></h1><p>Your moments. Found in seconds.</p>'+body+'</main>',**kw)
def admin():
 if not session.get('admin'):abort(403)
@app.route('/')
def home():return page('<section><h2>Find your event photos</h2><form action="/join" method="post"><input name="code" placeholder="Event access code" required><button>Open gallery</button></form></section><a href="/admin">Photographer dashboard</a>')
@app.post('/join')
def join():return redirect(url_for('gallery',code=request.form['code'].strip()))
@app.route('/admin',methods=['GET','POST'])
def dashboard():
 if request.method=='POST':
  password=os.environ.get('ADMIN_PASSWORD'); session['admin']=bool(password and hmac.compare_digest(request.form.get('password',''),password))
 if not session.get('admin'):return page('<form method="post"><input type="password" name="password" required placeholder="Admin password"><button>Sign in</button></form>')
 with db() as c: events=c.execute('select * from events').fetchall()
 return page('''<section><h2>Create event</h2><form action="/create" method="post"><input name="name" required maxlength="100" placeholder="Event name"><button>Create</button></form></section>{% for code,name in events %}<section><a href="{{url_for('manage',code=code)}}">{{name}}</a></section>{% endfor %}''',events=events)
@app.post('/create')
def create():
 admin(); code=secrets.token_urlsafe(12)
 with db() as c:c.execute('insert into events values (?,?)',(code,request.form['name']))
 return redirect(url_for('manage',code=code))
@app.route('/manage/<code>',methods=['GET','POST'])
def manage(code):
 admin()
 with db() as c:
  event=c.execute('select name from events where code=?',(code,)).fetchone()
  if not event:abort(404)
  if request.method=='POST':
   for f in request.files.getlist('photos'):
    try:
     im=Image.open(f.stream); im.thumbnail((2400,2400)); im=im.convert('RGB'); id=secrets.token_hex(16); im.save(root/(id+'.jpg'),quality=88); c.execute('insert into photos values (?,?,?)',(id,code,request.form.get('tag','').strip()))
    except (OSError,ValueError):continue
  count=c.execute('select count(*) from photos where code=?',(code,)).fetchone()[0]
 return page('''<h2>{{name}}</h2><p>{{count}} photos</p><section><a href="{{url_for('gallery',code=code)}}">Open attendee gallery</a><p>Access code: {{code}}</p><img width="180" src="{{url_for('qr',code=code)}}"></section><section><form method="post" enctype="multipart/form-data"><input type="file" name="photos" accept="image/*" multiple required><input name="tag" placeholder="Badge number or group tag"><button>Upload photos</button></form></section><a href="/admin">Back</a>''',name=event[0],code=code,count=count)
@app.get('/qr/<code>')
def qr(code):
 admin(); b=io.BytesIO(); qrcode.make(url_for('gallery',code=code,_external=True)).save(b,format='PNG'); return app.response_class(b.getvalue(),mimetype='image/png')
@app.get('/event/<code>')
def gallery(code):
 tag=request.args.get('tag','').strip()
 with db() as c:
  event=c.execute('select name from events where code=?',(code,)).fetchone()
  if not event:abort(404)
  photos=c.execute('select id from photos where code=? and tag=?',(code,tag)).fetchall() if tag else []
 return page('''<h2>{{name}}</h2><section><form><input name="tag" required placeholder="Your assigned badge or group tag"><button>Find photos</button></form><small>Photos are matched by photographer-assigned tags, not faces.</small></section>{% if tag %}<p>{{photos|length}} photos found</p>{% endif %}<div class="grid">{% for (id,) in photos %}<div><img loading="lazy" src="{{url_for('photo',code=code,id=id)}}"><a download href="{{url_for('photo',code=code,id=id)}}">Download</a></div>{% endfor %}</div>''',name=event[0],photos=photos,code=code,tag=tag)
@app.get('/photo/<code>/<id>')
def photo(code,id):
 with db() as c:
  if not c.execute('select 1 from photos where code=? and id=?',(code,id)).fetchone():abort(404)
 return send_from_directory(root,id+'.jpg')
if __name__=='__main__':app.run(host='0.0.0.0',port=int(os.environ.get('PORT',8000)))
