import secrets
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.hashers import make_password,check_password
from django.db.models import Q
from . import adapters, models as m
from .trading import require

def handle(request, name, d):
    user=request.user
    if name in ("signup","login","recover"):
        email=d["email"].lower()
        if name=="signup":
            require(not user.is_authenticated and not User.objects.filter(username=email).exists(),"가입할 수 없는 이메일입니다.")
            adapters.verify_identity(d["result"])
            validate_password(d["password"])
            member=User.objects.create_user(username=email,email=email,password=d["password"])
            m.Profile.objects.create(user=member,provider=d["provider"],phone=d["phone"])
            code=secrets.token_urlsafe(12)
            member.last_name=make_password(code)
            member.save()
            login(request,member)
            return "가입 완료. 데모 본인확인 코드를 따로 보관하세요. "+code
        member=User.objects.filter(username=email,is_active=True).first()
        if name=="recover":
            adapters.verify_identity(d["result"])
            require(member and check_password(d["secret"],member.last_name),"본인확인 정보를 확인하세요.")
            if d["path"]=="이메일 찾기":
                return "확인된 이메일 · "+member.email
            require(m.Profile.objects.get(user=member).provider=="이메일","외부 계정 비밀번호는 해당 서비스에서 변경하세요.")
            validate_password(d["password"],member)
            member.set_password(d["password"])
            member.save()
            return "비밀번호를 변경했습니다."
        require(member and m.Profile.objects.filter(user=member,provider=d["provider"]).exists(),"로그인 정보를 확인하세요.")
        if d["provider"]=="이메일":
            member=authenticate(request,username=email,password=d["password"])
            require(member,"로그인 정보를 확인하세요.")
        else:
            adapters.verify_identity(d["result"])
            require(check_password(d["password"],member.last_name),"발급된 데모 코드를 입력하세요.")
        login(request,member)
    elif name=="logout":
        logout(request)
    elif name=="profile":
        adapters.verify_identity(d["result"])
        profile=m.Profile.objects.get(user=user)
        require(check_password(d["secret"],user.last_name),"데모 본인확인 코드가 일치하지 않습니다.")
        profile.phone=d["phone"]
        profile.save()
        user.first_name=d["nickname"]
        user.save()
    elif name=="withdraw":
        profile=m.Profile.objects.get(user=user)
        busy=m.Order.objects.filter(Q(buyer=user)|Q(seller=user)).exclude(state__in=["완료","취소"]).exists()
        require(not(profile.restricted or busy or any(t.objects.filter(user=user,state="대기").exists() for t in (m.BuyBid,m.SellBid)) or m.Charge.objects.filter(user=user,kind__in=["보관비","페널티"]).exclude(state="승인").exists()),"진행 중 거래·입찰, 미납 또는 이용 제한을 확인하세요.")
        user.is_active=False
        user.save()
        logout(request)

def address(user, name, row, d):
    if name=="address-delete":
        row.delete()
    else:
        if d["primary"]:
            m.Address.objects.filter(user=user).update(primary=False)
        for key in ("recipient","phone","zip","street","detail","primary"):
            setattr(row,key,d[key])
        row.user=user
        row.save()
    rows=m.Address.objects.filter(user=user)
    if rows.exists() and not rows.filter(primary=True).exists():
        rows.filter(pk=rows.order_by("pk").first().pk).update(primary=True)

