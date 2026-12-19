from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from io import StringIO
from datetime import timedelta
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import connections,OperationalError
from django.test import TransactionTestCase
from django.utils import timezone
from . import trading,finance,logistics,models as m

class ConcurrentRequests(TransactionTestCase):
    def setUp(self):
        call_command("seed_market",stdout=StringIO())
        self.buyer=User.objects.get(first_name="buyer")
        self.opt=m.Option.objects.first()

    def simultaneous(self,first,second):
        barrier=Barrier(2)
        def run(fn):
            try:
                barrier.wait(timeout=5)
                fn()
                return "ok"
            except (ValidationError,OperationalError):
                return "blocked"
            finally:
                connections.close_all()
        with ThreadPoolExecutor(2) as pool:
            futures=[pool.submit(run,fn) for fn in (first,second)]
            return [f.result(timeout=15) for f in futures]

    def test_one_offer_two_requests(self):
        def buy():
            trading.submit(self.buyer,self.opt,"buy",90000,1,"instant")
        before=m.Order.objects.count()
        self.assertCountEqual(self.simultaneous(buy,buy),["ok","blocked"])
        self.assertEqual(m.Order.objects.count(),before+1)

    def test_hold_deadline_and_reply(self):
        order=trading.submit(self.buyer,self.opt,"buy",90000,1,"instant")
        finance.pay(m.Charge.objects.get(order=order),"승인")
        order.refresh_from_db()
        logistics.shipping(order,"데모","12345678")
        logistics.simulate(order,"입고")
        logistics.simulate(order,"보류","검수 사유")
        m.Inspection.objects.filter(order=order).update(until=timezone.now()-timedelta(seconds=1))
        def timeout():
            call_command("demo_tick",stdout=StringIO())
        def answer():
            logistics.hold_choice(order,"거절")
        self.simultaneous(timeout,answer)
        # A busy worker may be retried by the scheduler.
        timeout()
        order.refresh_from_db()
        self.assertEqual(order.decision,"무응답 합격")
        self.assertEqual(m.Notice.objects.filter(user=self.buyer,title="무응답 합격").count(),1)

