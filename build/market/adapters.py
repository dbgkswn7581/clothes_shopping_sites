from django.core.exceptions import ValidationError
from uuid import uuid4

RESULTS = ("승인", "거절", "처리 중")

def demo_result(choice):
    if choice not in RESULTS:
        raise ValidationError("데모 결과를 선택하세요.")
    return choice

def authorize(choice):
    return uuid4(), demo_result(choice)

def verify_identity(choice):
    if demo_result(choice) != "승인":
        raise ValidationError("데모 인증을 완료하지 못했습니다.")

