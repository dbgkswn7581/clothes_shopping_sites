from pathlib import Path
root=Path.home()/"Projects/kream"

def revise(name, before, after):
    file=root/name
    source=file.read_text(encoding="utf8")
    assert source.count(before)==1, name
    file.write_text(source.replace(before,after),encoding="utf8")

revise("market/actions.py", "            logistics.cancel(order)\n            if name==\"reject\":", """            if name=="cancel":
                require(not m.Charge.objects.filter(order=order,state="처리 중").exists(),"결제 결과 확인 후 요청하세요.")
                order.state="취소 요청"
                order.save(update_fields=["state"])
                return "주문 취소 요청이 접수되었습니다."
            logistics.cancel(order)
            if name=="reject":""")
revise("market/management/commands/demo_ops.py", '"offline","delay-fee","missing-fee"', '"offline","delay-fee","missing-fee","review-cancel","tracking"')
revise("market/management/commands/demo_ops.py", '            elif action=="offline":', '''            elif action=="review-cancel":
                order=m.Order.objects.get(pk=id,state="취소 요청")
                require(result in ("승인","거절"),"최종 결과를 선택하세요.")
                order.state="진행" if m.Charge.objects.filter(order=order,kind="구매",state="승인").exists() else "결제 대기"
                order.save(update_fields=["state"])
                if result=="승인":
                    logistics.cancel(order)
            elif action=="tracking":
                ship=m.Shipment.objects.get(order_id=id,order__state="진행")
                require(m.Process.objects.filter(order_id=id,stage="배송 중").exists() and ship.tracking and reason.strip(),"배송 중 운송장과 이동 내역이 필요합니다.")
                ship.movement=(ship.movement+" → "+reason.strip()).strip(" →")
                require(len(ship.movement)<=250,"이동 기록 최대 길이에 도달했습니다.")
                ship.save(update_fields=["movement"])
            elif action=="offline":''')
revise("market/logistics.py", 'm.Shipment.objects.filter(order=order).update(movement="배송 완료")', '''shipment=m.Shipment.objects.get(order=order)
        shipment.movement=(shipment.movement+" → 배송 완료").strip(" →")
        shipment.save(update_fields=["movement"])''')
revise("market/settings.py", 'LANGUAGE_CODE = "ko"', '''# Demo fixtures for the registration restriction branch.
DEMO_BLOCKED_EMAILS = {"restricted@demo.invalid"}
LANGUAGE_CODE = "ko"''')
revise("market/accounts.py","import secrets","import secrets\nfrom django.conf import settings")
revise("market/accounts.py",'require(not user.is_authenticated and not User.objects.filter(username=email).exists()', 'require(email not in settings.DEMO_BLOCKED_EMAILS and not user.is_authenticated and not User.objects.filter(username=email).exists()')

