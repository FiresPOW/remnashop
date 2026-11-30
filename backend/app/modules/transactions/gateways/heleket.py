from typing import cast

from app.modules.gateways import HeleketSettings
from app.modules.transactions.gateways.cryptomus import CryptomusGateway


# Docs: https://doc.heleket.com/
class HeleketGateway(CryptomusGateway):
    settings_model = HeleketSettings
    API_BASE = "https://api.heleket.com"

    @property
    def api_base(self) -> str:
        # checked as a base URL when saved: no query or fragment to cut
        api_url = cast(HeleketSettings, self.settings).api_url
        return api_url.strip().rstrip("/") if api_url else self.API_BASE
