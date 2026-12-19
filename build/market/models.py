from django.conf import settings
from django.db import models
import uuid


class Record(models.Model):
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Product(Record):
    name = models.CharField(max_length=250, blank=True)
    brand = models.CharField(max_length=250, blank=True)
    category = models.CharField(max_length=250, blank=True)
    model = models.CharField(max_length=250, blank=True)
    kind = models.CharField(max_length=250, blank=True)


class Option(Record):
    product = models.ForeignKey("Product", on_delete=models.PROTECT, related_name="+")
    label = models.CharField(max_length=250, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        unique_together = ("product", "label")


class Profile(Record):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    provider = models.CharField(max_length=250, blank=True)
    phone = models.CharField(max_length=250, blank=True)
    restricted = models.BooleanField(default=False)
    points = models.PositiveIntegerField(default=0)


class Address(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    recipient = models.CharField(max_length=250, blank=True)
    phone = models.CharField(max_length=250, blank=True)
    zip = models.CharField(max_length=250, blank=True)
    street = models.CharField(max_length=250, blank=True)
    detail = models.CharField(max_length=250, blank=True)
    primary = models.BooleanField(default=False)


class Favorite(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    option = models.ForeignKey("Option", on_delete=models.PROTECT, related_name="+")

    class Meta:
        unique_together = ("user", "option")


class Alert(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    option = models.ForeignKey("Option", on_delete=models.PROTECT, related_name="+")
    side = models.CharField(max_length=250, blank=True)
    price = models.PositiveIntegerField(default=0)
    notified = models.BooleanField(default=False)

    class Meta:
        unique_together = ("user", "option", "side", "price")


class Notice(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    title = models.CharField(max_length=250, blank=True)
    link = models.CharField(max_length=250, blank=True)
    seen = models.BooleanField(default=False)


class Stock(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    option = models.ForeignKey("Option", on_delete=models.PROTECT, related_name="+")
    quantity = models.PositiveIntegerField(default=0)
    available = models.PositiveIntegerField(default=0)
    state = models.CharField(max_length=250, blank=True)


class Order(Record):
    buyer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    seller = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    option = models.ForeignKey("Option", on_delete=models.PROTECT, related_name="+")
    price = models.PositiveIntegerField(default=0)
    method = models.CharField(max_length=250, blank=True)
    state = models.CharField(max_length=250, blank=True)
    store = models.BooleanField(default=False)
    decision = models.CharField(max_length=250, blank=True)
    decided = models.DateTimeField(null=True, blank=True)


class Process(Record):
    order = models.OneToOneField("Order", on_delete=models.PROTECT, related_name="+")
    stage = models.CharField(max_length=250, blank=True)
    deadline = models.DateTimeField()
    hold_store = models.BooleanField(default=False)
    completed = models.DateTimeField(null=True, blank=True)


class Shipment(Record):
    order = models.OneToOneField("Order", on_delete=models.PROTECT, related_name="+")
    carrier = models.CharField(max_length=250, blank=True)
    tracking = models.CharField(max_length=250, blank=True)
    destination = models.JSONField(default=dict)
    offline = models.BooleanField(default=False)
    movement = models.CharField(max_length=250, blank=True)


class Inspection(Record):
    order = models.OneToOneField("Order", on_delete=models.PROTECT, related_name="+")
    verdict = models.CharField(max_length=250, blank=True)
    reason = models.CharField(max_length=250, blank=True)
    photo = models.CharField(max_length=250, blank=True)
    until = models.DateTimeField(null=True, blank=True)


class BuyBid(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    option = models.ForeignKey("Option", on_delete=models.PROTECT, related_name="+")
    price = models.PositiveIntegerField(default=0)
    expires = models.DateTimeField()
    state = models.CharField(max_length=250, blank=True)
    order = models.ForeignKey("Order", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    token = models.UUIDField(default=uuid.uuid4, unique=True)


class SellBid(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    option = models.ForeignKey("Option", on_delete=models.PROTECT, related_name="+")
    price = models.PositiveIntegerField(default=0)
    expires = models.DateTimeField()
    state = models.CharField(max_length=250, blank=True)
    order = models.ForeignKey("Order", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    token = models.UUIDField(default=uuid.uuid4, unique=True)
    stock = models.ForeignKey("Stock", on_delete=models.PROTECT, related_name="+", null=True, blank=True)


class Claim(Record):
    order = models.ForeignKey("Order", on_delete=models.PROTECT, related_name="+")
    kind = models.CharField(max_length=250, blank=True)
    reason = models.CharField(max_length=250, blank=True)
    option = models.ForeignKey("Option", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    state = models.CharField(max_length=250, blank=True)


class Method(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    label = models.CharField(max_length=250, blank=True)


class Account(Record):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    holder = models.CharField(max_length=250, blank=True)
    masked = models.CharField(max_length=250, blank=True)


class Event(Record):
    name = models.CharField(max_length=250, blank=True)
    discount = models.PositiveIntegerField(default=0)
    minimum = models.PositiveIntegerField(default=0)


class Benefit(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    event = models.ForeignKey("Event", on_delete=models.PROTECT, related_name="+")
    used = models.BooleanField(default=False)


class Charge(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    order = models.ForeignKey("Order", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    stock = models.ForeignKey("Stock", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    reference = models.CharField(max_length=180, unique=True)
    kind = models.CharField(max_length=250, blank=True)
    amount = models.PositiveIntegerField(default=0)
    discount = models.PositiveIntegerField(default=0)
    points = models.PositiveIntegerField(default=0)
    benefit = models.ForeignKey("Benefit", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    state = models.CharField(max_length=250, blank=True)


class Attempt(Record):
    charge = models.ForeignKey("Charge", on_delete=models.PROTECT, related_name="+")
    result = models.CharField(max_length=250, blank=True)
    reference = models.UUIDField(default=uuid.uuid4, unique=True)


class Refund(Record):
    charge = models.ForeignKey("Charge", on_delete=models.PROTECT, related_name="+")
    reason = models.CharField(max_length=250, blank=True)
    amount = models.PositiveIntegerField(default=0)
    points = models.PositiveIntegerField(default=0)
    state = models.CharField(max_length=250, blank=True)
    reference = models.CharField(max_length=180, unique=True)


class Payout(Record):
    order = models.OneToOneField("Order", on_delete=models.PROTECT, related_name="+")
    amount = models.PositiveIntegerField(default=0)
    account = models.CharField(max_length=250, blank=True)
    due = models.DateTimeField()
    state = models.CharField(max_length=250, blank=True)
    recovery = models.PositiveIntegerField(default=0)


class Ledger(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    amount = models.IntegerField()
    reference = models.CharField(max_length=180, unique=True)


class Submission(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    key = models.UUIDField(default=uuid.uuid4, unique=True)

