import httpx

from app.config import settings
from app.integrations.media_service.schemas import MediaGenerationRequest, MediaGenerationResponse


class MediaServiceClient:
    def __init__(self) -> None:
        self.base_url = settings.media_service_base_url
        self.token = settings.media_service_token

    async def create_generation(self, request: MediaGenerationRequest) -> MediaGenerationResponse:
        headers = {"Content-Type": "application/json", "Idempotency-Key": str(request.request_id)}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.base_url}/v1/generations",
                json=request.model_dump(mode="json"),
                headers=headers,
            )
            response.raise_for_status()
            return MediaGenerationResponse(**response.json())


media_service_client = MediaServiceClient()
