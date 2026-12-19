from datetime import timedelta
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from . import models as m, policy as p

def require(condition, message):
    if not condition:
        raise ValidationError(message)

def notify(user, title, link):
    m.Notice.objects.create(user=user, title=title, link=link)

def expire(now):
    for model in (m.BuyBid, m.SellBid):
        for bid in model.objects.filter(state="대기", expires__lte=now):
            close(bid, "만료")

def close(bid, state):
    require(type(bid).objects.filter(pk=bid.pk, state="대기").update(state=state), "대기 입찰만 변경할 수 있습니다.")
    if isinstance(bid, m.SellBid) and bid.stock_id:
        m.Stock.objects.filter(pk=bid.stock_id).update(available=F("available")+1)

def bids(side):
    require(side in ("buy","sell"), "거래 유형을 확인하세요.")
    return (m.BuyBid, m.SellBid) if side=="buy" else (m.SellBid,m.BuyBid)

@transaction.atomic
def submit(user, option, side, price, days, mode, stock=None, prior=None, store=False):
    now = timezone.now()
    expire(now)
    model, other = bids(side)
    require(option.active and price > 0 and price % p.PRICE_STEP == 0 and 0 < days <= p.MAX_BID_DAYS, "거래 가능한 옵션, 가격 단위, 기한을 확인하세요.")
    if prior:
        require(prior.user_id==user.pk and prior.option_id==option.pk and isinstance(prior,model), "원 입찰을 확인하세요.")
        if mode=="convert":
            require(side=="buy", "구매입찰만 전환할 수 있습니다.")
            close(prior,"전환")
        else:
            require(prior.state in ("취소","만료"), "취소·만료된 입찰만 재등록할 수 있습니다.")
    if stock:
        require(side=="sell" and m.Stock.objects.filter(pk=stock.pk,user=user,option=option,state="판매 대기",available__gt=0).update(available=F("available")-1), "판매 가능 보관 수량을 확인하세요.")
    offers=other.objects.filter(option=option,state="대기",expires__gt=now).exclude(user=user)
    if side=="buy":
        match=offers.filter(price__lte=price).order_by("price","pk").first()
    else:
        match=offers.filter(price__gte=price).order_by("-price","pk").first()
    instant=mode in ("instant","convert")
    if instant:
        require(match and match.price==price, "상대 입찰이 변경되었습니다. 현재 가격을 확인하세요.")
    bid=None
    if not instant:
        extra={"stock":stock} if side=="sell" else {}
        bid=model.objects.create(user=user,option=option,price=price,expires=now+timedelta(days=days),state="대기",**extra)
    if not match:
        return bid
    buyer,seller=(user,match.user) if side=="buy" else (match.user,user)
    fast=stock or getattr(match,"stock",None)
    order=m.Order.objects.create(buyer=buyer,seller=seller,option=option,price=match.price,method="빠른배송" if fast else "일반배송",state="결제 대기",store=store and side=="buy")
    for entry in (match,bid):
        if entry:
            require(type(entry).objects.filter(pk=entry.pk,state="대기").update(order=order,state="체결"),"이미 체결되었습니다.")
    m.Process.objects.create(order=order,stage="결제 대기",deadline=now+timedelta(days=p.SHIPPING_DAYS))
    addr=m.Address.objects.filter(user=buyer).order_by("-primary","pk").values("recipient","phone","zip","street","detail").first()
    m.Shipment.objects.create(order=order,destination=addr or {})
    m.Charge.objects.create(user=buyer,order=order,kind="구매",amount=order.price,reference=f"order-{order.pk}",state="미결제")
    for member in (buyer,seller):
        notify(member,"입찰이 체결되었습니다.",f"/orders/{order.pk}/")
    return order

def check_alerts():
    for a in m.Alert.objects.filter(notified=False):
        _,other=bids(a.side)
        offers=other.objects.filter(option=a.option,state="대기",expires__gt=timezone.now()).exclude(user=a.user)
        hit=offers.filter(price__lt=a.price) if a.side=="buy" else offers.filter(price__gt=a.price)
        if hit.exists() and m.Alert.objects.filter(pk=a.pk,notified=False).update(notified=True):
            notify(a.user,"희망 가격 조건을 충족했습니다.",f"/products/{a.option.product_id}/")

