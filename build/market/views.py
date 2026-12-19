import uuid
from datetime import timedelta
from django.core.exceptions import ValidationError
from django.db import transaction, IntegrityError, OperationalError
from django.db.models import Q,Count
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404 as get,render,redirect
from django.http import Http404
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from . import models as m,policy
from .actions import ACTIONS,execute
from .forms import action_form

def link(name,pk=0):
    return (ACTIONS[name][0],f"/action/{name}/{pk}/")

def row(title,info="",links=()):
    return {"title":title,"info":info,"links":links}

def page(r,title,rows,**extra):
    return render(r,"market/page.html",dict(title=title,rows=rows,**extra))

def catalog(r):
    products=m.Product.objects.all()
    q=r.GET.get("q","").strip()
    if q:
        products=products.filter(Q(name__icontains=q)|Q(model__icontains=q)|Q(brand__icontains=q))
    for field in ("category","brand"):
        if r.GET.get(field):
            products=products.filter(**{field:r.GET[field]})
    ranking=r.GET.get("menu")=="rank"
    if ranking:
        counts=m.Order.objects.exclude(state="취소").values("option__product_id").annotate(n=Count("id"))
        scores={v["option__product_id"]:v["n"] for v in counts}
        products=sorted(products,key=lambda x:(-scores.get(x.pk,0),x.pk))
    else:
        products=products.order_by("name" if r.GET.get("sort")=="name" else "-pk")
    return page(r,"상품 랭킹" if ranking else "상품 탐색",[row(x.name,f"{x.brand} · {x.category} · {x.model}",[("상품 보기",f"/products/{x.pk}/")]) for x in products],catalog=True)

def product(r,pk):
    item=get(m.Product,pk=pk)
    options=m.Option.objects.filter(product=item)
    selected=r.GET.get("option")
    if selected:
        options=options.filter(pk=get(m.Option,product=item,pk=selected).pk) if selected.isdecimal() else options.none()
    rows=[]
    for opt in options:
        links=[link(n,opt.pk) for n in ("favorite","alert","buy","sell","buy-now","sell-now","stock")]
        rows.append(row(opt.label,item.kind+" · "+item.model,links))
        for model,title in ((m.SellBid,"판매"),(m.BuyBid,"구매")):
            bids=model.objects.filter(option=opt,state="대기",expires__gt=timezone.now()).values("price").annotate(qty=Count("id")).order_by("price" if model==m.SellBid else "-price")
            for b in (bids if r.user.is_authenticated else bids[:1]):
                rows.append(row(title+" 입찰",f"{opt.label} · {b['price']:,}원 · {b['qty']}개"))
    deals=m.Order.objects.filter(option__in=options).exclude(state="취소").order_by("-pk")
    if r.user.is_authenticated:
        period=r.GET.get("period","30")
        points=deals.filter(created__gte=timezone.now()-timedelta(days=int(period))) if period in ("30","90","180","365") else deals
        chart=list(reversed(list(points.values_list("price",flat=True)[:100])))
        for x in deals:
            rows.append(row("체결 거래",f"{x.option.label} · {x.price:,}원 · {timezone.localtime(x.created):%Y-%m-%d}"))
    else:
        chart=[]
    return page(r,item.name,rows,options=m.Option.objects.filter(product=item),product=item,chart=chart)

@login_required
def dashboard(r,section):
    u=r.user
    rows=[]
    if section in ("buy","sell"):
        buying=section=="buy"
        model=m.BuyBid if buying else m.SellBid
        for b in model.objects.filter(user=u).select_related("option__product").order_by("-pk"):
            ops=[section+"-cancel"]+(["convert"] if buying else []) if b.state=="대기" else ([section+"-again"] if b.state in ("만료","취소") else [])
            rows.append(row(f"{b.option.product.name} · {b.option.label}",f"{b.price:,}원 | {b.state} | 기한 {timezone.localtime(b.expires):%m-%d %H:%M}",[link(n,b.pk) for n in ops]))
        for o in m.Order.objects.filter(**({"buyer":u} if buying else {"seller":u})).order_by("-pk"):
            rows.append(row(f"주문 {o.pk} · {o.option.product.name}",f"{o.price:,}원 · {o.state}",[("상세",f"/orders/{o.pk}/")]))
    elif section=="saved":
        for x in m.Favorite.objects.filter(user=u):
            rows.append(row(x.option.product.name,x.option.label,[("보기",f"/products/{x.option.product_id}/"),link("favorite",x.option_id)]))
        for x in m.Alert.objects.filter(user=u):
            rows.append(row("가격 알림 · "+x.option.product.name,f"{x.option.label} · {'구매' if x.side=='buy' else '판매'} · {x.price:,}원",[link("alert-delete",x.pk)]))
    elif section=="storage":
        for s in m.Stock.objects.filter(user=u):
            rows.append(row(s.option.product.name,f"{s.option.label} · {s.state} · 판매 가능 {s.available}/{s.quantity}",[link(n,s.pk) for n in ("stock-sell","recall")]))
        for o in m.Order.objects.filter(Q(buyer=u)|Q(seller=u)):
            rows.append(row(f"주문 {o.pk} 배송",m.Process.objects.get(order=o).stage,[("배송 상세",f"/orders/{o.pk}/")]))
    elif section=="me":
        rows.append(row(u.email,u.first_name,[link(n) for n in ("profile","address","withdraw","logout")]))
        for a in m.Address.objects.filter(user=u):
            rows.append(row(a.recipient,("기본 · " if a.primary else "")+a.street+" "+a.detail,[link(n,a.pk) for n in ("address-edit","address-delete")]))
        for n in m.Notice.objects.filter(user=u).order_by("-pk"):
            rows.append(row(n.title,"읽음" if n.seen else "새 알림",[("관련 내역",n.link),link("notice",n.pk)]))
    elif section=="wallet":
        account=m.Account.objects.filter(user=u).first()
        rows.append(row("지갑",f"포인트 {m.Profile.objects.get(user=u).points:,} · 정산계좌 {account.masked if account else '미등록'}",[link("method"),link("account")]))
        for x in m.Method.objects.filter(user=u):
            rows.append(row(x.label,"데모 결제수단",[link("method-edit",x.pk),link("method-delete",x.pk)]))
        for c in m.Charge.objects.filter(user=u).order_by("-pk"):
            ops={"거절":["quote","pay"],"미결제":["quote","pay"],"처리 중":["resolve"]}.get(c.state,[])
            rows.append(row(f"{c.kind} · {c.reference}",f"청구 {c.amount:,}원 · {c.state} · 쿠폰 {c.discount:,}원 · 포인트 {c.points:,}",[link(n,c.pk) for n in ops]))
            for ref in m.Refund.objects.filter(charge=c):
                rows.append(row("환불 · "+ref.reason,f"{ref.amount:,}원 · {ref.state}"))
        for pay in m.Payout.objects.filter(order__seller=u):
            rows.append(row(f"주문 {pay.order_id} 정산",f"{pay.amount:,}원 · {pay.state} · {pay.account} · 예정일 {timezone.localtime(pay.due):%Y-%m-%d}"))
    else:
        raise Http404
    return page(r,{"buy":"구매 내역","sell":"판매 내역","saved":"관심상품·가격 알림","me":"마이페이지","storage":"보관·배송","wallet":"결제·정산"}[section],rows)

@login_required
def order_detail(r,pk):
    o=get(m.Order.objects.filter(Q(buyer=r.user)|Q(seller=r.user)),pk=pk)
    proc=get(m.Process,order=o)
    ship=get(m.Shipment,order=o)
    ops=["cancel","hold","confirm","exchange","return"] if o.buyer==r.user else ["shipping","hold-store","reject"]
    rows=[row(o.option.product.name,f"{o.option.label} · {o.price:,}원 · {o.state} · {o.method}",[link(n,pk) for n in ops]),row("진행 상태",proc.stage),row("배송지"," ".join(ship.destination.values()) or "미등록"),row("운송장",f"{ship.carrier} {ship.tracking} · {ship.movement or '이동 내역 미반영'}"),row("판매자 발송 기한",timezone.localtime(proc.deadline).strftime("%Y-%m-%d %H:%M")),row("구매 의사",o.decision or "제출 전")]
    if o.seller==r.user:
        rows.append(row("예상 정산",f"{o.price-o.price*policy.FEE_PERCENT//100:,}원 (수수료 {policy.FEE_PERCENT}%)"))
    for i in m.Inspection.objects.filter(order=o):
        rows.append(row("검수 "+i.verdict,i.reason+" "+i.photo))
    for c in m.Claim.objects.filter(order=o):
        rows.append(row(c.kind,c.reason+" · "+c.state))
    return page(r,f"주문 {pk}",rows)

@require_http_methods(["GET","POST"])
def action(r,name,pk=0):
    if name not in ACTIONS:
        raise Http404
    if name not in ("login","signup","recover") and not r.user.is_authenticated:
        return redirect("/login/")
    title,names=ACTIONS[name]
    initial={"token":uuid.uuid4(),"days":7,"points":0,"quantity":1}
    options={}
    if name=="exchange":
        order=get(m.Order,buyer=r.user,pk=pk)
        options["option"]=[(x.pk,x.label) for x in m.Option.objects.filter(product=order.option.product,active=True).exclude(pk=order.option_id)]
    if name=="quote":
        options["benefit"]=[("","선택 안 함")]+[(x.pk,x.event.name) for x in m.Benefit.objects.filter(user=r.user,used=False)]
    if name.endswith("-again") or name=="convert":
        b=get(m.SellBid if name.startswith("sell") else m.BuyBid,user=r.user,pk=pk)
        initial["price"]=b.price
    if name=="address-edit":
        a=get(m.Address,user=r.user,pk=pk)
        initial.update({k:getattr(a,k) for k in names.split()})
    if name in ("buy-now","sell-now","convert"):
        opt=b.option if name=="convert" else get(m.Option,pk=pk)
        model=m.BuyBid if name=="sell-now" else m.SellBid
        offer=model.objects.filter(option=opt,state="대기",expires__gt=timezone.now()).exclude(user=r.user).order_by("-price" if name=="sell-now" else "price","pk").first()
        initial["price"]=offer.price if offer else None
    hint={"login":"외부 인증 방식은 가입 시 발급된 데모 코드를 비밀번호 칸에 입력하세요.","stock":"보관비 3,000원 · 창고 이동은 운영 시뮬레이션에서 처리합니다.","account":"예금주는 프로필의 닉네임(미설정 시 이메일)과 일치해야 합니다."}.get(name,"")
    if name in ("pay","resolve"):
        c=get(m.Charge,user=r.user,pk=pk)
        hint=f"{c.kind} · 결제 예정 {r.session.get(f'quote-{pk}',[None,0,c.amount])[2]:,}원 · 데모 승인"
    form=action_form(names,r.POST if r.method=="POST" else None,initial,options)
    if r.method=="POST" and form.is_valid():
        try:
            with transaction.atomic():
                if r.user.is_authenticated:
                    m.Submission.objects.create(user=r.user,key=form.cleaned_data["token"])
                result=execute(r,name,pk,form.cleaned_data)
            messages.success(r,result or "처리했습니다.")
            return redirect("/me/" if name in ("login","signup","profile") else ("/wallet/" if name in ("quote","pay","resolve","method","account") else "/"))
        except ValidationError as exc:
            form.add_error(None," ".join(exc.messages))
        except IntegrityError:
            form.add_error(None,"이미 처리된 요청이거나 중복된 값입니다.")
        except OperationalError:
            form.add_error(None,"다른 처리가 진행 중입니다. 잠시 후 다시 시도하세요.")
    return render(r,"market/form.html",{"title":title,"form":form,"hint":hint})

