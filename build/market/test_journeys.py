import uuid
from datetime import timedelta
from io import StringIO
from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from . import models as m
from . import trading,finance,logistics

class Journeys(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_market",stdout=StringIO())
        cls.buyer=User.objects.get(first_name="buyer")
        cls.seller=User.objects.get(first_name="seller")
        cls.opt=m.Option.objects.first()

    def send(self,name,pk=0,success=True,**values):
        response=self.client.post(f"/action/{name}/{pk}/",{**values,"confirm":"on","token":uuid.uuid4()})
        self.assertEqual(response.status_code,302 if success else 200)
        if not success:
            self.assertTrue(response.context["form"].errors)
        return response

    def test_search_favorites_alerts(self):
        self.assertContains(self.client.get("/?q=CL-01"),"클라우드 러너")
        self.assertNotContains(self.client.get("/?q=unfindable"),"상품 보기")
        self.assertContains(self.client.get("/?menu=rank"),"월간")
        self.assertContains(self.client.get(f"/products/{self.opt.product_id}/"),"로그인하면")
        self.client.force_login(self.buyer)
        self.send("favorite",self.opt.pk)
        self.assertContains(self.client.get("/saved/"),self.opt.product.name)
        self.send("alert",self.opt.pk,side="buy",price=100000)
        self.send("alert",self.opt.pk,success=False,side="buy",price=100000)
        a=m.Alert.objects.get(user=self.buyer)
        self.assertTrue(a.notified)
        self.send("alert-delete",a.pk)
        self.send("favorite",self.opt.pk)
        self.assertFalse(m.Favorite.objects.filter(user=self.buyer).exists())

    def test_member_recovery_and_withdrawal(self):
        email="journey@example.invalid"
        pw="Journey!TestOne2026"
        response=self.send("signup",email=email,phone="01099876543",provider="이메일",password=pw,result="승인",consent="on")
        from django.contrib.messages import get_messages
        code=str(list(get_messages(response.wsgi_request))[-1]).split()[-1]
        self.send("profile",nickname="테스터",phone="01099876543",secret=code,result="승인")
        self.send("preferences",sms="on")
        self.send("address",recipient="받는이",phone="01099876543",zip="12345",street="도로",detail="101")
        a=m.Address.objects.get(user__email=email)
        self.send("address-edit",a.pk,recipient="변경",phone="01099876543",zip="12345",street="도로2",detail="102",primary="on")
        self.send("address-delete",a.pk)
        self.send("logout")
        self.send("find-email",phone="01099876543",secret=code,result="승인")
        self.send("recover",email=email,path="비밀번호 재설정",secret=code,result="승인",password="NewJourney!2026z")
        self.send("login",email=email,password="NewJourney!2026z",provider="이메일",result="승인")
        self.send("withdraw")
        self.assertFalse(User.objects.get(username=email).is_active)
        self.client.force_login(self.buyer)
        self.send("withdraw",success=False)

    def test_sell_now_sell_cancel_and_again(self):
        self.client.force_login(self.seller)
        self.send("sell",self.opt.pk,price=120000,days=3)
        bid=m.SellBid.objects.latest("pk")
        self.assertContains(self.client.get("/sell/"),"120,000원")
        self.send("sell-cancel",bid.pk)
        self.send("sell-again",bid.pk,price=123000,days=4)
        self.send("sell-now",self.opt.pk,price=70000)
        order=m.Order.objects.latest("pk")
        self.assertEqual(order.price,70000)
        self.send("reject",order.pk)
        charge=m.Charge.objects.get(order=order,kind="페널티")
        self.assertContains(self.client.get("/wallet/"),"페널티")
        self.send("pay",charge.pk,result="거절")
        self.send("pay",charge.pk,result="승인")
        self.send("ended-shipping",order.pk,carrier="데모",tracking="1234567890",shipped=True)
        self.assertContains(self.client.get(f"/orders/{order.pk}/"),"종료 거래 발송 접수")

    def test_storage_fast_and_recall(self):
        self.client.force_login(self.seller)
        self.send("stock",self.opt.pk,quantity=3)
        stock=m.Stock.objects.latest("pk")
        c=m.Charge.objects.get(stock=stock)
        self.send("pay",c.pk,result="처리 중")
        self.send("resolve",c.pk,result="승인")
        call_command("demo_ops","stock-ready",stock.pk,stdout=StringIO())
        self.send("stock-sell",stock.pk,price=80000,days=5,quantity=2)
        self.send("recall",stock.pk,success=False)
        self.client.force_login(self.buyer)
        self.send("buy-now",self.opt.pk,price=80000,store="on")
        order=m.Order.objects.latest("pk")
        self.assertEqual(order.method,"빠른배송")
        self.send("pay",m.Charge.objects.get(order=order).pk,result="승인")
        call_command("demo_ops","dispatch",order.pk,stdout=StringIO())
        owned=m.Stock.objects.get(user=self.buyer,option=self.opt)
        self.assertEqual(owned.available,1)
        self.send("recall",owned.pk)
        self.assertEqual(m.Stock.objects.get(pk=owned.pk).state,"회수 접수")

    def test_checkout_hold_and_refund(self):
        self.client.force_login(self.buyer)
        self.send("buy-now",self.opt.pk,price=90000)
        order=m.Order.objects.latest("pk")
        charge=m.Charge.objects.get(order=order)
        benefit=m.Benefit.objects.get(user=self.buyer)
        self.send("quote",charge.pk,benefit=benefit.pk,points=100)
        self.assertFalse(m.Benefit.objects.get(pk=benefit.pk).used)
        self.send("pay",charge.pk,result="승인")
        self.client.force_login(self.seller)
        self.send("hold-store",order.pk,store="on")
        self.send("shipping",order.pk,carrier="데모",tracking="123456789",shipped=True)
        self.send("shipping",order.pk,carrier="데모",tracking="123456780",shipped=True)
        call_command("demo_ops","receive",order.pk,stdout=StringIO())
        call_command("demo_ops","inspect-hold",order.pk,reason="흠집",photo="CL-01",stdout=StringIO())
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(f"/orders/{order.pk}/"),"흠집")
        self.send("hold",order.pk,answer="거절")
        call_command("demo_ops","refund",charge.pk,amount=88900,key="case-a",result="처리 중",stdout=StringIO())
        ref=m.Refund.objects.get(charge=charge)
        call_command("demo_ops","resolve-refund",ref.pk,result="승인",stdout=StringIO())
        self.assertContains(self.client.get("/wallet/"),"88,900원")

    def test_methods_and_account(self):
        self.client.force_login(self.buyer)
        self.send("method",label="추가 카드",result="승인")
        method=m.Method.objects.get(label="추가 카드")
        self.send("method-edit",method.pk,label="수정 카드",result="거절",success=False)
        self.send("method-edit",method.pk,label="수정 카드",result="승인")
        self.send("method-delete",method.pk)
        self.send("account",holder="다른 이름",masked="1234",result="승인",success=False)
        self.send("account",holder="buyer",masked="1234",result="승인")
        self.assertContains(self.client.get("/wallet/"),"****1234")

    def test_brand_confirmation_and_exchange(self):
        opt=m.Option.objects.filter(product__kind="브랜드").first()
        for kind in ("exchange","confirm","return"):
            trading.submit(self.seller,opt,"sell",85000,2,"bid")
            order=trading.submit(self.buyer,opt,"buy",85000,2,"instant")
            finance.pay(m.Charge.objects.get(order=order),"승인")
            order.refresh_from_db()
            logistics.shipping(order,"demo","12345678")
            for action in ("입고","합격","출고","배송 완료"):
                logistics.simulate(order,action)
            self.client.force_login(self.buyer)
            other=m.Option.objects.filter(product=opt.product).exclude(pk=opt.pk).get()
            self.send(kind,order.pk,option=other.pk,reason="사이즈")
            if kind=="confirm":
                self.assertTrue(m.Payout.objects.filter(order=order).exists())
            else:
                self.assertEqual(m.Claim.objects.get(order=order).state,"접수")

