from dishka import Provider, Scope, provide, provide_all

from app.modules.gateways.repository import GatewayRepository
from app.modules.gateways.usecases import (
    ClearMarkupUseCase,
    ClearRecommendedGatewayUseCase,
    ListGatewaysUseCase,
    ListMarkupsUseCase,
    ReorderGatewaysUseCase,
    SetGatewayActiveUseCase,
    SetMarkupUseCase,
    SetRecommendedGatewayUseCase,
    UpdateGatewayChannelsUseCase,
    UpdateGatewaySettingsUseCase,
)


class GatewaysProvider(Provider):
    scope = Scope.REQUEST

    gateway_repository = provide(GatewayRepository)
    use_cases = provide_all(
        ListGatewaysUseCase,
        UpdateGatewaySettingsUseCase,
        SetGatewayActiveUseCase,
        UpdateGatewayChannelsUseCase,
        ReorderGatewaysUseCase,
        SetRecommendedGatewayUseCase,
        ClearRecommendedGatewayUseCase,
        ClearMarkupUseCase,
        ListMarkupsUseCase,
        SetMarkupUseCase,
    )


def get_gateways_providers() -> list[Provider]:
    return [GatewaysProvider()]
