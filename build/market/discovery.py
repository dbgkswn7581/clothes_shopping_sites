from datetime import timedelta
from django.db.models import Count,Q
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.http import require_POST
from . import models as m

def recent(session,key,value):
    history=session.get(key,[])
    session[key]=[value,*[x for x in history if x!=value]][:8]

@require_POST
def forget(request):
    term=request.POST.get("term")
    request.session["recent_search"]=[x for x in request.session.get("recent_search",[]) if term and x!=term]
    return redirect("/")

def search(params):
    products=m.Product.objects.order_by("-pk")
    query=params.get("q","").strip()[:120]
    if query:
        products=products.filter(Q(name__icontains=query)|Q(model__icontains=query)|Q(brand__icontains=query))
    if params.get("category"):
        products=products.filter(category=params["category"])
    live=m.SellBid.objects.filter(state="대기",expires__gt=timezone.now())
    if params.get("fast"):
        live=live.filter(stock__isnull=False)
        products=products.filter(pk__in=live.values("option__product_id"))
    ranking=params.get("menu")=="rank"
    if ranking:
        span=30 if params.get("span")=="month" else 7
        deals=m.Order.objects.exclude(state__in=("취소","결제 대기")).filter(created__gte=timezone.now()-timedelta(days=span))
        if params.get("gender") in ("남성","여성"):
            deals=deals.filter(buyer__in=m.Profile.objects.filter(gender=params["gender"]).values("user_id"))
        if params.get("age") in ("20대","30대","40대 이상"):
            deals=deals.filter(buyer__in=m.Profile.objects.filter(age_band=params["age"]).values("user_id"))
        scores={x["option__product_id"]:x["n"] for x in deals.values("option__product_id").annotate(n=Count("id"))}
        if params.get("age") or params.get("gender"):
            products=products.filter(pk__in=scores)
        return sorted(products,key=lambda x:(-scores.get(x.pk,0),x.pk))
    for field in ("brand","color","gender"):
        if params.get(field):
            products=products.filter(**{field:params[field]})
    if params.get("size"):
        products=products.filter(pk__in=m.Option.objects.filter(label=params["size"]).values("product_id"))
    for param,lookup in (("min","price__gte"),("max","price__lte")):
        val=params.get(param,"")
        if val:
            if not val.isdecimal() or len(val)>10:
                return products.none()
            live=live.filter(**{lookup:int(val)})
            products=products.filter(pk__in=live.values("option__product_id"))
    return products.order_by("name" if params.get("sort")=="name" else "-pk")

