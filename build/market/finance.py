from datetime import timedelta
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from . import models as m, adapters, policy
from .trading import require, notify

def quote(charge, benefit, points):
    profile=m.Profile.objects.get(user=charge.user)
    discount=0
    if benefit:
        require(benefit.user_id==charge.user_id and not benefit.used and charge.amount>=benefit.event.minimum,"쿠폰 사용 조건을 확인하세요.")
        discount=min(benefit.event.discount,charge.amount)
    require(0<=points<=min(profile.points,charge.amount-discount),"사용 가능한 포인트를 확인하세요.")
    return discount,charge.amount-discount-points

@transaction.atomic
def pay(charge, result, benefit=None, points=0, resolve=False):
    charge.refresh_from_db()
    require(m.Method.objects.filter(user=charge.user).exists(),"데모 결제수단을 등록하세요.")
    if charge.kind=="구매":
        require(charge.order.state=="결제 대기","종료된 주문입니다.")
    if resolve:
        require(charge.state=="처리 중","처리 중인 승인만 조회할 수 있습니다.")
        attempt=m.Attempt.objects.get(charge=charge,result="처리 중")
        attempt.result=adapters.demo_result(result)
        attempt.save()
    else:
        require(charge.state in ("미결제","거절"),"이미 제출한 결제입니다.")
        require(charge.kind=="구매" or (not benefit and not points),"비용에는 혜택을 사용할 수 없습니다.")
        charge.discount,_=quote(charge,benefit,points)
        charge.benefit,charge.points=benefit,points
        ref,result=adapters.authorize(result)
        m.Attempt.objects.create(charge=charge,reference=ref,result=result)
        if benefit:
            benefit.used=True
            benefit.save()
        profile=m.Profile.objects.get(user=charge.user)
        profile.points-=points
        profile.save()
    if result=="거절":
        if charge.benefit:
            charge.benefit.used=False
            charge.benefit.save()
        profile=m.Profile.objects.get(user=charge.user)
        profile.points+=charge.points
        profile.save()
    if result=="승인":
        if charge.points:
            m.Ledger.objects.create(user=charge.user,amount=-charge.points,reference=charge.reference)
        if charge.kind=="구매":
            order=charge.order
            order.state="진행"
            order.save()
            m.Process.objects.filter(order=order).update(stage="출고 대기" if order.method=="빠른배송" else "발송 대기")
    charge.state=result
    charge.save()
    notify(charge.user,f"{charge.kind} 결제 · {result}","/wallet/")

@transaction.atomic
def refund(charge, amount, key, result):
    require(charge.kind=="구매" and charge.state=="승인" and charge.order.state in ("취소","반품 승인"),"확정된 반환 사유가 없습니다.")
    total=charge.amount-charge.discount-charge.points
    prior=m.Refund.objects.filter(charge=charge).exclude(state="거절")
    reserved=prior.aggregate(s=Sum("amount"))["s"] or 0
    require(not prior.filter(state="처리 중").exists() and 0<=amount<=total-reserved and (amount>0 or (total==0 and not prior.exists())), "환불 가능 금액을 확인하세요.")
    points=charge.points if reserved+amount==total else 0
    row=m.Refund.objects.create(charge=charge,amount=amount,points=points,reference=key,reason=charge.order.state,state=adapters.demo_result(result))
    finish_refund(row)
    return row

def finish_refund(row):
    if row.state!="승인":
        return
    if row.points:
        profile=m.Profile.objects.get(user=row.charge.user)
        profile.points+=row.points
        profile.save()
        m.Ledger.objects.create(user=profile.user,amount=row.points,reference=f"refund-{row.pk}")
    payout=m.Payout.objects.filter(order=row.charge.order,state="지급 완료").first()
    if payout:
        payout.recovery=min(payout.amount,payout.recovery+row.amount)
        payout.save()

def prepare_payout(order):
    account=m.Account.objects.filter(user=order.seller).first()
    require(account,"판매자 정산계좌를 등록하세요.")
    return m.Payout.objects.get_or_create(order=order,defaults={"amount":order.price-order.price*policy.FEE_PERCENT//100,"account":account.masked,"due":timezone.now()+timedelta(days=policy.PAYOUT_DAYS),"state":"지급 예정"})[0]

def payout(row,result,resolve=False):
    allowed=("처리 중",) if resolve else ("지급 예정","거절")
    require(row.order.state=="완료" and row.due<=timezone.now() and row.state in allowed,"지급 요건 또는 예정일을 확인하세요.")
    row.state="지급 완료" if adapters.demo_result(result)=="승인" else result
    row.save()

