from django.core.management.base import BaseCommand,CommandError
from django.core.exceptions import ValidationError,ObjectDoesNotExist
from django.db import transaction
from market import models as m, logistics, finance, adapters
from market.trading import require

class Command(BaseCommand):
    help="로컬 운영 시뮬레이션. ID는 작업 종류별 주문·보관·요청·청구·환불·정산 번호입니다."

    def add_arguments(self,p):
        p.add_argument("action",choices=["receive","inspect-pass","inspect-hold","inspect-fail","dispatch","deliver","stock-ready","approve-claim","refund","resolve-refund","payout","resolve-payout"])
        p.add_argument("id",type=int)
        p.add_argument("--reason",default="")
        p.add_argument("--photo",default="")
        p.add_argument("--amount",type=int,default=0)
        p.add_argument("--key")
        p.add_argument("--result",choices=adapters.RESULTS,default="승인")

    @transaction.atomic
    def handle(self,action,id,reason,photo,amount,key,result,**options):
        stages={"receive":"입고","inspect-pass":"합격","inspect-hold":"보류","inspect-fail":"불합격","dispatch":"출고","deliver":"배송 완료"}
        try:
            if action in stages:
                logistics.simulate(m.Order.objects.get(pk=id),stages[action],reason,photo)
            elif action=="stock-ready":
                s=m.Stock.objects.get(pk=id,state="보관 신청")
                require(not m.Charge.objects.filter(stock=s).exclude(state="승인").exists(),"미납 보관비가 있습니다.")
                s.state,s.available="판매 대기",s.quantity
                s.save()
            elif action=="approve-claim":
                c=m.Claim.objects.get(pk=id,state="접수")
                c.state="승인"
                c.save()
                c.order.state=c.kind+" 승인"
                c.order.save()
            elif action=="refund":
                require(key,"고유 --key를 입력하세요.")
                finance.refund(m.Charge.objects.get(pk=id),amount,key,result)
            elif action=="resolve-refund":
                row=m.Refund.objects.get(pk=id,state="처리 중")
                row.state=result
                row.save()
                finance.finish_refund(row)
            else:
                finance.payout(m.Payout.objects.get(pk=id),result,action=="resolve-payout")
        except (ValidationError,ObjectDoesNotExist) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write("OK")

