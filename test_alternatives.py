from datetime import timedelta
from io import StringIO
from django.contrib.auth.models import User
from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from . import finance, logistics, models as m, trading


class AlternativeFlows(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_market", stdout=StringIO())
        cls.buyer=User.objects.get(first_name="buyer")
        cls.option=m.Option.objects.first()

    def test_identity_timeout_restriction_and_providers(self):
        url="/action/signup/0/"
        data=dict(email="restricted@demo.invalid",password="Example!471490",phone="01012345678",provider="이메일",result="승인",consent="on")
        data["token"]=self.client.get(url).context["form"].initial["token"]
        self.assertContains(self.client.post(url,data),"가입할 수 없는 이메일")
        session=self.client.session
        token,created=session["identity-signup"]
        session["identity-signup"]=[token,created-3600]
        session.save()
        self.assertContains(self.client.post(url,data),"만료")
        self.assertFalse(User.objects.filter(email=data["email"]).exists())
        for provider in ("네이버","Apple","휴대폰"):
            profile=m.Profile.objects.get(user=self.buyer)
            profile.provider=provider
            profile.save()
            self.buyer.last_name=make_password("local-check")
            self.buyer.save()
            for result,code,status in [("처리 중","local-check",200),("승인","wrong",200),("승인","local-check",302)]:
                page=self.client.get("/login/")
                response=self.client.post("/login/",dict(token=page.context["form"].initial["token"],email=self.buyer.email,provider=provider,password=code,result=result))
                self.assertEqual(response.status_code,status)
            self.client.logout()

    def test_catalog_filters_history_and_quotes(self):
        opt=self.option
        name=opt.product.name
        self.assertContains(self.client.get("/",{"q":name}),"인기 검색어")
        self.assertTrue(m.PopularTerm.objects.filter(term=name.casefold()).exists())
        self.assertContains(self.client.get("/",{"size":opt.label,"brand":opt.product.brand,"min":"89000","max":"91000"}),name)
        self.assertNotContains(self.client.get("/",{"size":"unknown","max":"10000"}),"상품 보기")
        self.assertContains(self.client.get("/?show=1"),"상품 더 보기")
        page=self.client.get(f"/products/{opt.product_id}/")
        self.assertContains(page,"검수 예시")
        seller=User.objects.get(first_name="seller")
        trading.submit(seller,opt,"sell",90000,7,"bid")
        self.client.force_login(self.buyer)
        page=self.client.get(f"/products/{opt.product_id}/",{"option":opt.pk})
        self.assertContains(page,"90,000원 · 2개")
        order=trading.submit(self.buyer,opt,"buy",90000,1,"instant")
        finance.pay(m.Charge.objects.get(order=order),"승인")
        m.Order.objects.filter(pk=order.pk).update(created=timezone.now()-timedelta(days=60))
        for period,points in [("30",[]),("90",[90000])]:
            page=self.client.get(f"/products/{opt.product_id}/",{"option":opt.pk,"period":period,"sort":"price"})
            self.assertEqual(page.context["chart"],points)
            self.assertContains(page,"체결 거래")

    def test_cancel_review_and_transit(self):
        order=trading.submit(self.buyer,self.option,"buy",90000,1,"instant")
        self.client.force_login(self.buyer)
        path=f"/action/cancel/{order.pk}/"
        def request_cancel():
            form=self.client.get(path).context["form"]
            self.assertEqual(self.client.post(path,dict(token=form.initial["token"],confirm="on")).status_code,302)
        request_cancel()
        order.refresh_from_db()
        self.assertEqual(order.state,"취소 요청")
        call_command("demo_ops","review-cancel",order.pk,result="거절",stdout=StringIO())
        request_cancel()
        call_command("demo_ops","review-cancel",order.pk,result="승인",stdout=StringIO())
        order.refresh_from_db()
        self.assertEqual(order.state,"취소")
        opt=m.Option.objects.filter(product__kind="브랜드").first()
        order=trading.submit(self.buyer,opt,"buy",90000,1,"instant")
        finance.pay(m.Charge.objects.get(order=order),"승인")
        order.refresh_from_db()
        logistics.shipping(order,"데모","12345678")
        for step in ("입고","합격","출고"):
            logistics.simulate(order,step)
        self.assertContains(self.client.get(f"/orders/{order.pk}/"),"미반영")
        call_command("demo_ops","tracking",order.pk,reason="물류센터 도착",stdout=StringIO())
        self.assertContains(self.client.get(f"/orders/{order.pk}/"),"물류센터 도착")

