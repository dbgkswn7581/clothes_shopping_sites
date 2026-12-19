import uuid
from datetime import timedelta
from io import StringIO
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from . import finance,logistics,models as m,trading

class MarketTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_market",stdout=StringIO())
        cls.buyer=User.objects.get(first_name="buyer")
        cls.seller=User.objects.get(first_name="seller")
        cls.operator=User.objects.get(first_name="operator")
        cls.opt=m.Option.objects.first()

    def deal(self):
        return trading.submit(self.buyer,self.opt,"buy",90000,1,"instant")

    def post(self,path,**data):
        return self.client.post(path,{"token":uuid.uuid4(),**data})

    def test_member_and_address(self):
        data=dict(email="new@example.invalid",password="Demonstration!5598",provider="이메일",phone="01012345678",consent=True)
        self.post("/action/signup/0/",result="거절",**data)
        self.assertFalse(User.objects.filter(email=data["email"]).exists())
        self.assertEqual(self.post("/action/signup/0/",result="승인",**data).status_code,302)
        self.assertEqual(self.post("/action/address/0/",recipient="홍길동",phone=data["phone"],zip="12345",street="가로",detail="1호",primary=True).status_code,302)
        self.assertTrue(m.Address.objects.get(recipient="홍길동").primary)
        self.post("/action/logout/0/",confirm=True)
        self.assertEqual(self.client.get("/me/").status_code,302)
        self.assertEqual(self.post("/login/",email=data["email"],password=data["password"],provider="이메일",result="승인").status_code,302)

    def test_role_pages(self):
        for user in (self.buyer,self.seller,self.operator):
            self.client.force_login(user)
            for url in ("/","/saved/","/buy/","/sell/","/storage/","/wallet/","/me/",f"/products/{self.opt.product_id}/"):
                with self.subTest(user=user.pk,url=url):
                    self.assertEqual(self.client.get(url).status_code,200)
        self.assertEqual(self.client.get("/admin/").status_code,200)

    def test_access(self):
        order=self.deal()
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get(f"/orders/{order.pk}/").status_code,404)
        self.assertEqual(self.post(f"/action/cancel/{order.pk}/",confirm=True).status_code,404)
        self.client.force_login(self.seller)
        self.assertEqual(self.post(f"/action/hold/{order.pk}/",confirm=True,answer="진행").status_code,404)

    def test_options_and_expiry(self):
        for price,days in [(0,1),(1001,7),(1000,0),(1000,31)]:
            with self.assertRaises(ValidationError):
                trading.submit(self.buyer,self.opt,"buy",price,days,"bid")
        self.opt.active=False
        with self.assertRaises(ValidationError):
            trading.submit(self.buyer,self.opt,"buy",1000,2,"bid")
        self.opt.refresh_from_db()
        call_command("demo_tick",stdout=StringIO())
        self.assertTrue(m.BuyBid.objects.filter(state="만료").exists())

    def test_match_and_duplicate(self):
        path=f"/action/buy/{self.opt.pk}/"
        self.client.force_login(self.buyer)
        data=dict(price=90000,days=7,confirm=True,token=uuid.uuid4())
        before=m.Order.objects.count()
        for _ in range(2):
            self.client.post(path,data)
        self.assertEqual(m.Order.objects.count(),before+1)
        order=m.Order.objects.latest("pk")
        self.assertTrue(m.SellBid.objects.filter(order=order,state="체결").exists())
        bid=m.BuyBid.objects.get(order=order)
        with self.assertRaises(ValidationError):
            trading.close(bid,"취소")
        with self.assertRaises(ValidationError):
            trading.submit(self.buyer,self.opt,"buy",90000,7,"convert",prior=bid)

    def test_cancel_relist_convert(self):
        b=trading.submit(self.buyer,self.opt,"buy",10000,7,"bid")
        trading.close(b,"취소")
        b.refresh_from_db()
        new=trading.submit(self.buyer,self.opt,"buy",20000,8,"bid",prior=b)
        self.assertNotEqual(new.pk,b.pk)
        with self.assertRaises(ValidationError):
            trading.submit(self.buyer,self.opt,"buy",50000,1,"convert",prior=new)
        new.refresh_from_db()
        self.assertEqual(new.state,"대기")
        order=trading.submit(self.buyer,self.opt,"buy",90000,1,"convert",prior=new)
        self.assertEqual(order.price,90000)

    def test_stock_reservation(self):
        stock=m.Stock.objects.filter(user=self.seller).first()
        opt=stock.option
        stock.available=1
        stock.save()
        with self.assertRaises(ValidationError):
            trading.submit(self.buyer,opt,"sell",200000,1,"bid",stock)
        b=trading.submit(self.seller,opt,"sell",200000,7,"bid",stock)
        with self.assertRaises(ValidationError):
            trading.submit(self.seller,opt,"sell",200000,1,"bid",stock)
        trading.close(b,"취소")
        stock.refresh_from_db()
        self.assertEqual(stock.available,1)

    def test_alert_threshold(self):
        a=m.Alert.objects.create(user=self.buyer,option=self.opt,side="buy",price=90000)
        trading.check_alerts()
        self.assertFalse(m.Alert.objects.get(pk=a.pk).notified)
        a.price+=1
        a.save()
        trading.check_alerts()
        trading.check_alerts()
        self.assertEqual(m.Notice.objects.filter(user=self.buyer,title__contains="희망 가격").count(),1)

    def test_money(self):
        o=self.deal()
        c=m.Charge.objects.get(order=o)
        b=m.Benefit.objects.get(user=self.buyer)
        self.assertEqual(finance.quote(c,b,500),(1000,88500))
        self.assertFalse(b.used)
        finance.pay(c,"거절",b,500)
        finance.pay(c,"처리 중",b,500)
        with self.assertRaises(ValidationError):
            finance.pay(c,"승인",b,500)
        finance.pay(c,"승인",resolve=True)
        self.assertEqual(m.Attempt.objects.filter(charge=c).count(),2)
        self.assertEqual(m.Profile.objects.get(user=self.buyer).points,1500)
        logistics.cancel(o)
        finance.refund(c,50000,"part","승인")
        with self.assertRaises(ValidationError):
            finance.refund(c,40000,"over","승인")
        finance.refund(c,38500,"rest","승인")
        self.assertEqual(m.Profile.objects.get(user=self.buyer).points,2000)

    def test_shipping_hold(self):
        o=self.deal()
        finance.pay(m.Charge.objects.get(order=o),"승인")
        o.refresh_from_db()
        logistics.shipping(o,"데모","12345678")
        proc=m.Process.objects.get(order=o)
        proc.deadline=timezone.now()-timedelta(seconds=1)
        proc.save()
        with self.assertRaises(ValidationError):
            logistics.shipping(o,"데모","98765432")
        logistics.simulate(o,"입고")
        logistics.simulate(o,"보류","접착 흔적","demo-photo")
        i=m.Inspection.objects.get(order=o)
        i.until=timezone.now()-timedelta(seconds=1)
        i.save()
        with self.assertRaises(ValidationError):
            logistics.hold_choice(o,"거절")
        for _ in range(2):
            call_command("demo_tick",stdout=StringIO())
        o.refresh_from_db()
        self.assertEqual(o.decision,"무응답 합격")
        with self.assertRaises(ValidationError):
            logistics.hold_choice(o,"거절")
        logistics.simulate(o,"출고")
        logistics.simulate(o,"배송 완료")
        pay=m.Payout.objects.get(order=o)
        m.Account.objects.filter(user=o.seller).update(masked="****1234")
        self.assertEqual(pay.account,"****0000")
        with self.assertRaises(ValidationError):
            finance.payout(pay,"승인")
        pay.due=timezone.now()
        pay.save()
        finance.payout(pay,"처리 중")
        with self.assertRaises(ValidationError):
            finance.payout(pay,"승인")
        finance.payout(pay,"승인",resolve=True)
        with self.assertRaises(ValidationError):
            finance.payout(pay,"승인")

    def test_storage_and_penalty(self):
        s=m.Stock.objects.filter(user=self.seller).first()
        c=m.Charge.objects.create(user=self.seller,stock=s,kind="페널티",reference="test-fee",amount=5000,state="미결제")
        with self.assertRaises(ValidationError):
            logistics.recall(s)
        finance.pay(c,"승인")
        with self.assertRaises(ValidationError):
            finance.pay(c,"승인")
        logistics.recall(s)
        self.assertEqual(s.state,"회수 접수")
        self.assertEqual(m.Attempt.objects.filter(charge=c).count(),1)

    def test_brand_only(self):
        o=self.deal()
        o.state="진행"
        o.save()
        m.Process.objects.filter(order=o).update(stage="배송 완료",completed=timezone.now())
        with self.assertRaises(ValidationError):
            logistics.claim(o,"반품","사이즈",None)
        opt=m.Option.objects.filter(product__kind="브랜드").first()
        o.option=opt
        o.save()
        with self.assertRaises(ValidationError):
            logistics.claim(o,"교환","사이즈",self.opt)
        logistics.claim(o,"반품","사이즈",None)
        self.assertEqual(m.Claim.objects.get(order=o).state,"접수")
        self.assertFalse(m.Refund.objects.exists())

