import re
from http.cookiejar import CookieJar
from pathlib import Path
from threading import Thread
from urllib.parse import urlencode
from urllib.request import build_opener,HTTPCookieProcessor,ProxyHandler
from wsgiref.simple_server import make_server
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.management.base import BaseCommand
from django.conf import settings
from market.wsgi import application

class Command(BaseCommand):
    help="독립적인 로컬 WSGI 서버에 실제 HTTP와 폼 로그인 요청을 보냅니다."

    def add_arguments(self,p):
        p.add_argument("--port",type=int,default=0)

    def handle(self,port,**options):
        with make_server("127.0.0.1",port,StaticFilesHandler(application)) as server:
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                base=f"http://127.0.0.1:{server.server_port}"
                creds=(Path(settings.BASE_DIR)/"DEMO_LOCAL.txt").read_text(encoding="utf8")
                users=re.findall(r"(\S+@demo.invalid)  password=(\S+)",creds)
                assert len(users)==3
                for user,password in users:
                    web=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
                    with web.open(base+"/login/",timeout=5) as response:
                        html=response.read().decode()
                    data=dict(re.findall(r'name="(csrfmiddlewaretoken|token)" value="([^"]+)"',html))
                    data.update(email=user,password=password,provider="이메일",result="승인")
                    with web.open(base+"/login/",urlencode(data).encode(),timeout=5) as response:
                        assert response.url.endswith("/me/") and user in response.read().decode()
                    paths=["/","/buy/","/sell/","/storage/","/wallet/","/products/1/","/static/market/base.css","/static/market/CL-01.png"]
                    if user.startswith("operator"):
                        paths.append("/admin/")
                    for path in paths:
                        with web.open(base+path,timeout=5) as response:
                            assert response.status==200 and response.read()
                    self.stdout.write(f"{base} {user} OK")
            finally:
                server.shutdown()
                thread.join()

