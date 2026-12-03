from dishka import Provider, Scope, provide, provide_all

from app.modules.connect_guide.branding import ShopBranding
from app.modules.connect_guide.panel import PanelSubpageConfigs
from app.modules.connect_guide.panel_sync import GuidePanelSync
from app.modules.connect_guide.repository import ConnectGuideRepository
from app.modules.connect_guide.usecases import (
    CreateConnectGuideUseCase,
    DeleteConnectGuideUseCase,
    GetConnectGuideUseCase,
    GetPublicConnectGuideUseCase,
    LinkConnectGuideUseCase,
    ListConnectGuidesUseCase,
    ListPanelConfigsUseCase,
    PushConnectGuideUseCase,
    ResetConnectGuideUseCase,
    UpdateConnectGuideSettingsUseCase,
    UpdateConnectGuideUseCase,
)


class ConnectGuideProvider(Provider):
    scope = Scope.REQUEST

    connect_guide_repository = provide(ConnectGuideRepository)
    panel_subpage_configs = provide(PanelSubpageConfigs)
    shop_branding = provide(ShopBranding)
    guide_panel_sync = provide(GuidePanelSync)
    use_cases = provide_all(
        GetConnectGuideUseCase,
        GetPublicConnectGuideUseCase,
        UpdateConnectGuideUseCase,
        PushConnectGuideUseCase,
        ResetConnectGuideUseCase,
        ListConnectGuidesUseCase,
        UpdateConnectGuideSettingsUseCase,
        CreateConnectGuideUseCase,
        LinkConnectGuideUseCase,
        DeleteConnectGuideUseCase,
        ListPanelConfigsUseCase,
    )


def get_connect_guide_providers() -> list[Provider]:
    return [ConnectGuideProvider()]
