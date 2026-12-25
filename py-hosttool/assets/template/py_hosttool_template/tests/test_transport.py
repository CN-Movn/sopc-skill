"""传输槽位：打开、接收、发送应答与有界关闭。"""

import time

from hosttool import protocol, transport


def _pump(app, predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def test_manual_transport_open_send_ack_and_shutdown(app):
    worker = transport.TransportWorker(mode="manual")
    opened, received, sent = [], [], []
    worker.opened.connect(opened.append)
    worker.received.connect(lambda generation, data: received.append(data))
    worker.sent.connect(lambda generation, data: sent.append(data))
    worker.start()
    try:
        assert worker.request_open({"mode": "manual"}) is True
        assert _pump(app, lambda: bool(opened))

        frame = protocol.encode_frame(protocol.KIND_COMMAND, 1, bytes([0x04]))
        assert worker.send(frame) is True
        assert _pump(app, lambda: bool(sent) and bool(received))
        assert sent[0] == frame
        ack = protocol.FrameParser().feed(received[0])
        assert ack and ack[0].kind == protocol.KIND_ACK
        assert ack[0].payload[0] == 0x04
    finally:
        assert worker.shutdown() is True
    assert worker.isRunning() is False


def test_manual_transport_accepts_explicit_generation(app):
    worker = transport.TransportWorker(mode="manual")
    opened = []
    worker.opened.connect(opened.append)
    worker.start()
    try:
        assert worker.request_open({"mode": "manual"}, generation=7) is True
        assert _pump(app, lambda: opened == [7])
    finally:
        assert worker.shutdown() is True


def test_transport_shutdown_without_open_is_safe():
    worker = transport.TransportWorker(mode="manual")
    assert worker.shutdown() is True
    assert worker.isRunning() is False


def test_transport_reports_queue_full():
    worker = transport.TransportWorker(mode="manual")
    accepted = [worker.send(b"x") for _ in range(200)]
    assert False in accepted


def test_create_transport_supports_demo_and_serial_shutdown():
    demo_worker = transport.create_transport("demo")
    assert isinstance(demo_worker, transport.TransportWorker)
    assert demo_worker.shutdown() is True

    serial_worker = transport.create_transport("serial")
    assert isinstance(serial_worker, transport.SerialTransportWorker)
    assert serial_worker.shutdown() is True
