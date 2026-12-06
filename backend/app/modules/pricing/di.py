from dishka import Provider, Scope, provide

from app.modules.pricing.repository import PricingRepository


class PricingProvider(Provider):
    scope = Scope.REQUEST

    pricing_repository = provide(PricingRepository)


def get_pricing_providers() -> list[Provider]:
    return [PricingProvider()]
