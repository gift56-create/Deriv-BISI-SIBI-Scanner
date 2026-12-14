import threading, queue, asyncio
from datetime import datetime
from kivy.app import App
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import StringProperty
from kivy.uix.boxlayout import BoxLayout
from scanner import DerivScanner

KV = """
<Root>:
    orientation: "vertical"
    padding: "12dp"
    spacing: "8dp"
    canvas.before:
        Color:
            rgba: (0.045, 0.06, 0.09, 1)
        Rectangle:
            pos: self.pos
            size: self.size
    Label:
        text: "DERIV SMART BISI / SIBI"
        size_hint_y: None
        height: "42dp"
        bold: True
        font_size: "20sp"
        color: (0.3, 0.85, 0.95, 1)
    Label:
        text: "FIRST PURGE ONLY  •  FAIL CISD = DEAD"
        size_hint_y: None
        height: "24dp"
        font_size: "12sp"
        color: (0.8, 0.85, 0.9, 1)
    Label:
        text: root.status
        size_hint_y: None
        height: "34dp"
        color: (0.4, 1, 0.65, 1)
    GridLayout:
        cols: 2
        size_hint_y: None
        height: "90dp"
        spacing: "6dp"
        Label:
            text: "Markets\\n" + root.markets
            halign: "center"
        Label:
            text: "Signals\\n" + root.signals
            halign: "center"
        Label:
            text: "BISI\\n" + root.bisi
            halign: "center"
        Label:
            text: "SIBI\\n" + root.sibi
            halign: "center"
    BoxLayout:
        size_hint_y: None
        height: "48dp"
        spacing: "8dp"
        Button:
            text: "START SCANNER"
            on_release: app.start_scanner()
            background_color: (0.08, 0.48, 0.32, 1)
        Button:
            text: "STOP"
            on_release: app.stop_scanner()
            background_color: (0.62, 0.18, 0.18, 1)
    Label:
        text: "LIVE ACTIVITY"
        size_hint_y: None
        height: "26dp"
        bold: True
        halign: "left"
        text_size: self.size
    ScrollView:
        do_scroll_x: False
        Label:
            id: logs
            text: root.log_text
            size_hint_y: None
            height: self.texture_size[1]
            text_size: self.width, None
            halign: "left"
            valign: "top"
            font_size: "12sp"
            color: (0.85, 0.9, 0.94, 1)
"""

class Root(BoxLayout):
    status = StringProperty("STOPPED")
    markets = StringProperty("0")
    signals = StringProperty("0")
    bisi = StringProperty("0")
    sibi = StringProperty("0")
    log_text = StringProperty("Ready. Press START SCANNER.")

class DerivMobileApp(App):
    def build(self):
        Builder.load_string(KV)
        self.root_widget = Root()
        self.events = queue.Queue()
        self.stop_event = threading.Event()
        self.worker = None
        Clock.schedule_interval(self.drain_events, 0.4)
        return self.root_widget

    def start_scanner(self):
        if self.worker and self.worker.is_alive():
            return
        self.stop_event.clear()
        self.root_widget.status = "CONNECTING…"
        self.worker = threading.Thread(target=self.run_engine, daemon=True)
        self.worker.start()

    def run_engine(self):
        scanner = DerivScanner(self.events, self.stop_event)
        asyncio.run(scanner.run())

    def stop_scanner(self):
        self.stop_event.set()
        self.events.put(("log", "Stop requested…"))
        self.root_widget.status = "STOPPING…"

    def drain_events(self, _dt):
        while True:
            try:
                kind, value = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                lines = (self.root_widget.log_text + "\n" + str(value)).splitlines()
                self.root_widget.log_text = "\n".join(lines[-160:])
            elif kind == "status":
                self.root_widget.status = value
            elif kind == "stats":
                self.root_widget.markets = str(value.get("markets", 0))
                self.root_widget.signals = str(value.get("signals", 0))
                self.root_widget.bisi = str(value.get("BISI", 0))
                self.root_widget.sibi = str(value.get("SIBI", 0))

if __name__ == "__main__":
    DerivMobileApp().run()
