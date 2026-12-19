from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from market import models as m, trading, logistics

class Command(BaseCommand):
    help="만료 입찰, 검수 보류 기한과 가격 알림을 처리합니다."

    @transaction.atomic
    def handle(self,**options):
        now=timezone.now()
        trading.expire(now)
        for i in m.Inspection.objects.filter(verdict="보류",until__lte=now,order__state="진행",order__decision=""):
            logistics.hold_choice(i.order,"진행",auto=True)
        trading.check_alerts()
        self.stdout.write("OK")

