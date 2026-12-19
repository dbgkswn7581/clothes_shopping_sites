from django.shortcuts import get_object_or_404 as get
from django.utils import timezone
from . import accounts, adapters, finance, logistics, models as m, policy, trading
from .trading import require

# Label and input fields also drive the confirmation screen.
ACTIONS={
"signup":("회원가입","email password provider phone result consent"),"login":("로그인","email provider password result"),"logout":("로그아웃","confirm"),"recover":("계정 접근 복구","email path secret result password"),"profile":("회원정보 변경","nickname phone secret result"),"withdraw":("회원 탈퇴","confirm"),
"address":("배송지 추가","recipient phone zip street detail primary"),"address-edit":("배송지 변경","recipient phone zip street detail primary"),"address-delete":("배송지 삭제","confirm"),
"favorite":("관심 등록·해제","confirm"),"alert":("가격 알림 추가","side price"),"alert-delete":("가격 알림 삭제","confirm"),"notice":("알림 읽음","confirm"),
"buy":("구매 입찰","price days store confirm"),"sell":("판매 입찰","price days confirm"),"buy-now":("즉시 구매","price store confirm"),"sell-now":("즉시 판매","price confirm"),
"buy-cancel":("구매 입찰 취소","confirm"),"sell-cancel":("판매 입찰 취소","confirm"),"buy-again":("구매 입찰 재등록","price days confirm"),"sell-again":("판매 입찰 재등록","price days confirm"),"convert":("즉시 구매 전환","price store confirm"),
"stock":("판매 전 보관 신청","quantity confirm"),"stock-sell":("보관 상품 판매","price days quantity confirm"),"recall":("보관 상품 회수","confirm"),
"cancel":("주문 취소","confirm"),"reject":("판매 거부 · 페널티 5,000원","confirm"),"confirm":("브랜드 구매확정","confirm"),"exchange":("브랜드 교환","reason option confirm"),"return":("브랜드 반품","reason confirm"),"shipping":("발송정보 등록·변경","carrier tracking shipped"),"hold":("보류 구매 의사","answer confirm"),"hold-store":("검수 보류 시 창고보관 설정","store confirm"),
"method":("데모 결제수단 등록","label result"),"method-edit":("결제수단 변경","label result"),"method-delete":("결제수단 삭제","confirm"),"account":("데모 정산계좌 등록·변경","holder masked result"),"quote":("혜택·최종 결제금액 확인","benefit points"),"pay":("결제 승인 요청","result confirm"),"resolve":("기존 승인 결과 확인","result confirm")}

def execute(request,name,pk,d):
    u=request.user
    if name in ("signup","login","recover","logout","profile","withdraw"):
        return accounts.handle(request,name,d)
    if name.startswith("address"):
        row=m.Address() if name=="address" else get(m.Address,pk=pk,user=u)
        accounts.address(u,name,row,d)
    elif name=="alert-delete":
        get(m.Alert,pk=pk,user=u).delete()
    elif name=="notice":
        n=get(m.Notice,pk=pk,user=u)
        n.seen=True
        n.save()
    elif name in ("favorite","alert","stock"):
        opt=get(m.Option,pk=pk,active=True)
        if name=="favorite":
            row,new=m.Favorite.objects.get_or_create(user=u,option=opt)
            if not new:
                row.delete()
        elif name=="alert":
            require(d["price"]>0 and m.Alert.objects.filter(user=u).count()<policy.MAX_ALERTS,"알림 희망가 또는 등록 상한을 확인하세요.")
            _,new=m.Alert.objects.get_or_create(user=u,option=opt,side=d["side"],price=d["price"])
            require(new,"이미 등록된 알림입니다.")
            trading.check_alerts()
        else:
            require(0<d["quantity"]<=policy.MAX_STOCK,"신청 수량은 1~20개입니다.")
            stock=m.Stock.objects.create(user=u,option=opt,quantity=d["quantity"],state="보관 신청")
            m.Charge.objects.create(user=u,stock=stock,kind="보관비",amount=policy.STORAGE_FEE,reference=f"storage-{stock.pk}",state="미결제")
    elif name=="recall":
        logistics.recall(get(m.Stock,user=u,pk=pk))
    elif name.startswith(("buy","sell")) or name in ("stock-sell","convert"):
        side="buy" if name.startswith("buy") or name=="convert" else "sell"
        model,_=trading.bids(side)
        prior=stock=None
        if name.endswith(("-cancel","-again")) or name=="convert":
            prior=get(model,user=u,pk=pk)
            require(prior.expires>timezone.now() or prior.state=="만료","기한이 지났습니다. 만료 처리를 실행하세요.")
            if name.endswith("-cancel"):
                trading.close(prior,"취소")
                return
            opt=prior.option
            stock=getattr(prior,"stock",None)
        elif name=="stock-sell":
            stock=get(m.Stock,user=u,pk=pk)
            opt=stock.option
        else:
            opt=get(m.Option,pk=pk)
        quantity=d.get("quantity",1)
        require(0<quantity<=policy.MAX_STOCK,"수량을 확인하세요.")
        mode="instant" if name.endswith("-now") else ("convert" if name=="convert" else "bid")
        for _ in range(quantity):
            trading.submit(u,opt,side,d["price"],d.get("days",1),mode,stock,prior,d.get("store",False))
        trading.check_alerts()
    elif name in ("cancel","reject","confirm","exchange","return","shipping","hold","hold-store"):
        seller=name in ("reject","shipping","hold-store")
        order=get(m.Order,pk=pk,**({"seller":u} if seller else {"buyer":u}))
        proc=m.Process.objects.get(order=order)
        if name in ("cancel","reject"):
            require(order.state in ("진행","결제 대기") and proc.stage in ("결제 대기","발송 대기"),"취소·거부 가능 단계가 지났습니다.")
            logistics.cancel(order)
            if name=="reject":
                m.Charge.objects.create(order=order,user=u,kind="페널티",reference=f"reject-{order.pk}",amount=policy.PENALTY,state="미결제")
        elif name=="shipping":
            logistics.shipping(order,d["carrier"],d["tracking"])
        elif name=="hold":
            logistics.hold_choice(order,d["answer"])
        elif name=="hold-store":
            require(proc.stage in ("발송 대기","발송 완료","검수 중"),"설정 변경 가능 단계가 지났습니다.")
            proc.hold_store=d["store"]
            proc.save()
        else:
            opt=get(m.Option,pk=d["option"]) if d.get("option") else None
            logistics.claim(order,{"confirm":"구매확정","exchange":"교환","return":"반품"}[name],d.get("reason",""),opt)
    elif name.startswith("method"):
        row=m.Method(user=u) if name=="method" else get(m.Method,user=u,pk=pk)
        if name=="method-delete":
            require(not m.Charge.objects.filter(user=u,state="처리 중").exists(),"승인 처리 중입니다.")
            row.delete()
        else:
            adapters.verify_identity(d["result"])
            row.label=d["label"]
            row.save()
    elif name=="account":
        adapters.verify_identity(d["result"])
        require(d["holder"]==(u.first_name or u.username) and d["masked"].isdigit() and len(d["masked"])==4,"프로필 이름과 계좌 끝 네 자리를 확인하세요.")
        m.Account.objects.update_or_create(user=u,defaults={"holder":d["holder"],"masked":"****"+d["masked"]})
    else:
        charge=get(m.Charge,user=u,pk=pk)
        key=f"quote-{charge.pk}"
        if name=="quote":
            benefit=get(m.Benefit,user=u,pk=d["benefit"]) if d.get("benefit") else None
            require(charge.kind=="구매" or (not benefit and not d["points"]),"비용에는 혜택을 사용할 수 없습니다.")
            discount,total=finance.quote(charge,benefit,d["points"])
            request.session[key]=[benefit.pk if benefit else None,d["points"],total]
            return f"원금 {charge.amount:,}원 · 쿠폰 {discount:,}원 · 포인트 {d['points']:,}원 · 최종 {total:,}원. 지갑에서 결제를 확정하세요."
        benefit_id,points,total=request.session.get(key,[None,0,charge.amount])
        benefit=get(m.Benefit,user=u,pk=benefit_id) if benefit_id else None
        if name=="pay":
            require(finance.quote(charge,benefit,points)[1]==total,"변경된 결제금액을 확인하세요.")
        finance.pay(charge,d["result"],benefit,points,name=="resolve")

