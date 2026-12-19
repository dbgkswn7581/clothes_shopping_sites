from datetime import timedelta
from django.utils import timezone
from django.db import transaction
from . import models as m, policy as p
from .finance import prepare_payout
from .trading import require, notify

def cancel(order):
    require(not m.Charge.objects.filter(order=order,state="처리 중").exists(),"처리 중인 결제 결과를 먼저 확인하세요.")
    order.state="취소"
    order.save()
    m.Process.objects.filter(order=order).update(stage="거래 종료",completed=timezone.now())

@transaction.atomic
def hold_choice(order, answer, auto=False):
    order.refresh_from_db()
    inspection=m.Inspection.objects.get(order=order)
    require(order.state=="진행" and inspection.verdict=="보류" and not order.decision,"이미 확정되었거나 보류 상태가 아닙니다.")
    expired=timezone.now()>=inspection.until
    require(expired==auto and answer in ("진행","거절"),"응답 기한 또는 선택을 확인하세요.")
    order.decision="무응답 합격" if auto else answer
    order.decided=timezone.now()
    order.save()
    if answer=="거절":
        cancel(order)
    else:
        m.Process.objects.filter(order=order).update(stage="출고 대기")
    notify(order.buyer,order.decision,f"/orders/{order.pk}/")

def shipping(order,carrier,tracking,offline=False):
    proc=m.Process.objects.get(order=order)
    ship=m.Shipment.objects.get(order=order)
    require(order.state=="진행" and proc.stage in ("발송 대기","발송 완료") and timezone.now()<=proc.deadline,"발송 등록·변경 기한 또는 단계를 확인하세요.")
    require(not ship.offline,"오프라인 접수처에서 변경하세요.")
    require(carrier.strip() and tracking.isdigit() and 8<=len(tracking)<=20,"택배사와 운송장 번호를 확인하세요.")
    ship.carrier,ship.tracking,ship.offline=carrier,tracking,offline
    ship.save()
    proc.stage="발송 완료"
    proc.save()

@transaction.atomic
def simulate(order, action, reason="", photo=""):
    proc=m.Process.objects.get(order=order)
    require(order.state=="진행","진행 중인 주문을 선택하세요.")
    if action=="입고":
        require(proc.stage=="발송 완료","판매자 발송을 먼저 등록하세요.")
        proc.stage="검수 중"
    elif action in ("합격","보류","불합격"):
        require(proc.stage=="검수 중" and (action=="합격" or reason),"검수 단계와 사유를 확인하세요.")
        m.Inspection.objects.create(order=order,verdict=action,reason=reason,photo=photo,until=timezone.now()+timedelta(hours=p.HOLD_HOURS) if action=="보류" else None)
        if action=="불합격":
            cancel(order)
            return
        proc.stage="검수 보류" if action=="보류" else "출고 대기"
    elif action=="출고":
        require(proc.stage=="출고 대기","출고 대기 상태를 확인하세요.")
        if order.store:
            m.Stock.objects.create(user=order.buyer,option=order.option,quantity=1,available=1,state="판매 대기")
            proc.stage="보관 완료"
        else:
            proc.stage="배송 중"
            m.Shipment.objects.filter(order=order).update(carrier="데모택배",tracking=f"90000000{order.pk}",movement="")
    elif action=="배송 완료":
        require(proc.stage=="배송 중","배송 중 상태를 확인하세요.")
        m.Shipment.objects.filter(order=order).update(movement="배송 완료")
        proc.stage="배송 완료"
    else:
        require(False,"지원하지 않는 단계입니다.")
    if proc.stage in ("배송 완료","보관 완료"):
        proc.completed=timezone.now()
        if order.option.product.kind!="브랜드":
            prepare_payout(order)
            order.state="완료"
            order.save()
    proc.save()
    notify(order.buyer,proc.stage,f"/orders/{order.pk}/")

def claim(order, kind, reason, option):
    proc=m.Process.objects.get(order=order)
    require(order.option.product.kind=="브랜드" and order.state=="진행" and proc.stage=="배송 완료" and proc.completed+timedelta(days=p.CLAIM_DAYS)>=timezone.now(),"브랜드 배송 완료 후 신청 기간을 확인하세요.")
    require(not m.Claim.objects.filter(order=order,state="접수").exists(),"이미 요청이 접수되었습니다.")
    if kind=="구매확정":
        prepare_payout(order)
        order.state="완료"
        order.save()
        return
    require(kind in ("반품","교환") and reason.strip(),"사유를 입력하세요.")
    if kind=="교환":
        require(option and option.active and option.product_id==order.option.product_id and option!=order.option,"동일 상품의 다른 옵션을 선택하세요.")
    m.Claim.objects.create(order=order,kind=kind,reason=reason,option=option,state="접수")

def recall(stock):
    require(stock.state=="판매 대기" and stock.available==stock.quantity,"판매 대기 상태와 잔여 수량을 확인하세요.")
    require(m.Account.objects.filter(user=stock.user).exists() and m.Method.objects.filter(user=stock.user).exists(),"정산계좌와 결제수단이 필요합니다.")
    require(not m.Profile.objects.get(user=stock.user).restricted and not m.Charge.objects.filter(user=stock.user,kind__in=["보관비","페널티"]).exclude(state="승인").exists(),"이용 제한 또는 미납 비용이 있습니다.")
    stock.state="회수 접수"
    stock.available=0
    stock.save()

