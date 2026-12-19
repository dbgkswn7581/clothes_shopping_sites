import secrets
from datetime import timedelta
from django.contrib.auth.models import User
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from market import models as m,trading,finance

class Command(BaseCommand):
    help="학습 전용 계정과 상품을 만듭니다. 신규 비밀번호와 본인확인 코드는 최초 실행 시 표시됩니다."

    @transaction.atomic
    def handle(self,**opts):
        people=[]
        for role in ("buyer","seller","operator"):
            email=f"{role}@demo.invalid"
            user,new=User.objects.get_or_create(username=email,defaults={"email":email,"first_name":role})
            if new:
                password=secrets.token_urlsafe(15)
                code=secrets.token_urlsafe(12)
                user.set_password(password)
                user.last_name=make_password(code)
                user.is_superuser=user.is_staff=role=="operator"
                user.save()
                self.stdout.write(f"{email}  password={password}  verification={code}")
                m.Profile.objects.create(user=user,provider="이메일",points=2000)
                m.Method.objects.create(user=user,label="데모 카드 0000")
                m.Account.objects.create(user=user,holder=role,masked="****0000")
                m.Address.objects.create(user=user,recipient=role,phone="010-0000-0000",zip="00000",street="데모로 1",detail="101호",primary=True)
                event,_=m.Event.objects.get_or_create(name="학습 쿠폰",defaults={"minimum":10000,"discount":1000})
                m.Benefit.objects.create(user=user,event=event)
            people.append(user)
        buyer,seller,_=people
        for name,kind,category,code in [("클라우드 러너","리셀","신발","CL-01"),("스튜디오 셔츠","브랜드","상의","ST-02")]:
            prod,new=m.Product.objects.get_or_create(model=code,defaults={"name":name,"brand":"November Studio","category":category,"kind":kind})
            if not new:
                continue
            for size in (("260","270") if kind=="리셀" else ("M","L")):
                opt=m.Option.objects.create(product=prod,label=size)
                trading.submit(seller,opt,"sell",90000,7,"bid")
                trading.submit(buyer,opt,"buy",70000,7,"bid")
            m.Stock.objects.create(user=seller,option=opt,quantity=3,available=3,state="판매 대기")
            for result in ("처리 중","거절"):
                trading.submit(seller,opt,"sell",100000,7,"bid")
                price=m.SellBid.objects.filter(option=opt,state="대기").order_by("price").first().price
                order=trading.submit(buyer,opt,"buy",price,1,"instant")
                finance.pay(m.Charge.objects.get(order=order),result)
            m.BuyBid.objects.create(user=buyer,option=opt,price=50000,expires=timezone.now()-timedelta(days=1),state="대기")
        self.stdout.write("Seed OK")

