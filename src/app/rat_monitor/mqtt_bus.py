from __future__ import annotations

import json
import threading
import paho.mqtt.client as mqtt
from .config import MqttConfig


class MqttBus:
    def __init__(self, config: MqttConfig):
        self.config = config
        self.should_save = False
        self._lock = threading.Lock()
        self.client = mqtt.Client()
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    def start(self) -> None:
        self.client.connect(self.config.broker, self.config.port, 60)
        self.client.loop_start()

    def _on_connect(self, client, userdata, flags, rc):
        client.subscribe(self.config.topic_save_control)
        self.publish_status("connected", f"mqtt connected rc={rc}")

    def _on_message(self, client, userdata, msg):
        if msg.topic != self.config.topic_save_control:
            return
        try:
            data = json.loads(msg.payload.decode("utf-8"))
            command = data.get("command")
            with self._lock:
                if command == "start_save":
                    self.should_save = True
                    self.publish_status("success", "saving started")
                elif command == "stop_save":
                    self.should_save = False
                    self.publish_status("success", "saving stopped")
        except Exception as exc:
            self.publish_status("error", str(exc))

    def saving_enabled(self) -> bool:
        with self._lock:
            return self.should_save

    def publish_json(self, topic: str, payload: dict | list) -> None:
        self.client.publish(topic, json.dumps(payload, ensure_ascii=False))

    def publish_status(self, status: str, message: str) -> None:
        self.publish_json(self.config.topic_save_status, {"status": status, "message": message})

