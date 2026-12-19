from django import forms
from .adapters import RESULTS

LABELS = dict(email="이메일", password="비밀번호", secret="데모 본인확인 코드", provider="인증 방식", result="데모 처리 결과", consent="필수 약관 동의", nickname="닉네임", phone="연락처", recipient="수령인", zip="우편번호", street="기본 주소", detail="상세 주소", primary="기본 배송지", price="가격 (원)", days="입찰 기간 (일)", quantity="수량", store="창고 보관 선택", reason="사유", carrier="택배사", tracking="운송장 번호", points="사용할 포인트", benefit="사용할 쿠폰", holder="데모 예금주", masked="데모 계좌 끝 네 자리", label="결제수단 별칭", answer="구매 의사", option="교환 희망 옵션", confirm="내용 확인", side="구매·판매 유형", shipped="실제 발송 완료", path="복구 방식")

def action_form(names,data=None,initial=None,options=None):
    fields={}
    options=options or {}
    choices={"result":[(s,s) for s in RESULTS], "provider":[(s,s) for s in ("이메일","네이버","Apple","휴대폰")], "side":[("buy","구매"),("sell","판매")], "answer":[(s,s) for s in ("진행","거절")], "path":[(s,s) for s in ("이메일 찾기","비밀번호 재설정")], **options}
    for n in names.split():
        label=LABELS[n]
        if n in choices:
            fields[n]=forms.ChoiceField(label=label,choices=choices[n],required=n not in ("benefit","option"))
        elif n in ("price","days","quantity","points"):
            fields[n]=forms.IntegerField(label=label,min_value=0,max_value=1000000000)
        elif n in ("confirm","primary","store","consent","shipped"):
            fields[n]=forms.BooleanField(label=label,required=n not in ("store","primary"))
        elif n=="email":
            fields[n]=forms.EmailField(label=label)
        else:
            fields[n]=forms.CharField(label=label,max_length=150,widget=forms.PasswordInput if n in ("password","secret") else forms.TextInput)
    fields["token"]=forms.UUIDField(widget=forms.HiddenInput)
    return type("ActionForm",(forms.Form,),fields)(data,initial=initial)

