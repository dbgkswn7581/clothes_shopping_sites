from pathlib import Path
import re
r=Path.home()/'Projects/kream'
out=Path(__file__).resolve().parent.parent/'outputs'
for name in ('README.md','ASSUMPTIONS.md','requirements-lock.txt'):
    with (r/name).open('xb') as f:
        f.write((out/name).read_bytes())
p=r/'UC_COVERAGE.md'
s=p.read_text(encoding='utf8').replace('2026-11-30','2026-12-01').replace('21개','24개').replace('test_concurrency.py에서','test_concurrency.py, test_alternatives.py에서')
updates={
'01-01':('데모 연동','identity_timeout_restriction_and_providers','이메일 가입·중복 제한과 제한 계정 분기. 추천인은 선택 입력'),
'01-02':('데모 연동','identity_timeout_restriction_and_providers','거절·미확정·만료 시 후속 처리 차단'),
'01-03':('데모 연동','identity_timeout_restriction_and_providers','네이버·Apple·휴대폰 인증 성공 및 잘못된 코드 차단'),
'02-01':('구현','catalog_filters_history_and_quotes','인기 검색 집계·최근 검색·기획전 바로가기'),
'02-02':('부분 구현','catalog_filters_history_and_quotes','추천·랭킹·신상·기획 및 더 보기. 추가 조회 통신 실패 전용 복구 UI 미구현'),
'02-03':('부분 구현','catalog_filters_history_and_quotes','옵션·브랜드·가격 조합 검사. 인구통계 랭킹의 모든 조합은 미검증'),
'02-04':('부분 구현','catalog_filters_history_and_quotes','95점 사유·이미지는 예시 1건. 독립적인 95점 재고와 연결되지 않음'),
'02-05':('구현','catalog_filters_history_and_quotes','30일·90일 그래프와 전체 체결 목록의 범위 분리 확인'),
'02-06':('구현','catalog_filters_history_and_quotes','옵션 내 같은 가격의 두 판매입찰 수량 합계 확인'),
'03-08':('데모 연동','cancel_review_and_transit','취소 접수·운영 거절·재접수·승인 후 종료 확인'),
'05-09':('데모 연동','cancel_review_and_transit','운송장 발급 직후 미반영·택배 이동 내역 수신 후 표시 확인'),
'06-03':('부분 구현','checkout_hold_and_refund','쿠폰·포인트·총액 검증. 즉시 구매는 매물 확보 후 결제 금액 확정'),
}
lines=[]
for line in s.splitlines():
    if line.startswith('| UC-'):
        cols=[x.strip() for x in line.strip('|').split('|')]
        if cols[0][3:] in updates:
            state,test,note=updates[cols[0][3:]]
            cols[5:]=['test_'+test,state,note]
            line='| '+' | '.join(cols)+' |'
    lines.append(line)
s='\n'.join(lines)+'\n'
assert len(set(re.findall(r'^\| (UC-\d+-\d+) \|',s,re.M)))==60
for path in (p,out/p.name):
    path.write_text(s,encoding='utf8')
from collections import Counter
print(Counter(x.split('|')[7].strip() for x in lines if x.startswith('| UC-')))

