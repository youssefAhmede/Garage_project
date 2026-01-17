from django.urls import path
from .consumers import ParkingConsumer

websocket_urlpatterns = [
    path("ws/parking/", ParkingConsumer.as_asgi()),
]
