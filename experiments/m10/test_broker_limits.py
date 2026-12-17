"""Reduced offline broker queue test using a fresh loopback Mosquitto."""
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import threading
import time

import paho.mqtt.client as mqtt
import pytest


def test_bounded_offline_broker_queue(tmp_path):
    broker = shutil.which("mosquitto")
    passwd = shutil.which("mosquitto_passwd")
    if not broker or not passwd:
        pytest.skip("isolated broker toolchain unavailable")
    password=secrets.token_hex(16)
    passwords=tmp_path/"passwords"
    passwords.write_text("fixture:"+password+"\n")
    env=dict(os.environ)
    libraries=Path(broker).parents[1]/"lib/x86_64-linux-gnu"
    if libraries.is_dir():
        env["LD_LIBRARY_PATH"]=str(libraries)+":"+env.get("LD_LIBRARY_PATH","")
    assert subprocess.run([passwd,"-U",str(passwords)],env=env,capture_output=True).returncode==0
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    config=tmp_path/"mosquitto.conf"
    config.write_text(f"listener {port} 127.0.0.1\nallow_anonymous false\npassword_file {passwords}\n"
                      "max_queued_messages 2\nmax_queued_bytes 8\n")
    process=subprocess.Popen([broker,"-c",str(config)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    clients=[]
    try:
        for _ in range(50):
            try:
                with socket.create_connection(("127.0.0.1",port),.1):
                    break
            except OSError:
                if process.poll() is not None:
                    pytest.fail("loopback broker exited")
                time.sleep(.02)

        def connect(identity, *, persistent=False):
            client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id=identity,clean_session=not persistent)
            client.username_pw_set("fixture",password)
            client.connect("127.0.0.1",port)
            clients.append(client)
            return client

        subscribed=threading.Event()
        subscriber=connect("offline",persistent=True)
        subscriber.on_connect=lambda c,*_:c.subscribe("limits/data",qos=1)
        subscriber.on_subscribe=lambda *_:subscribed.set()
        subscriber.loop_start()
        assert subscribed.wait(3)
        subscriber.disconnect()
        subscriber.loop_stop()

        publisher=connect("writer")
        publisher.loop_start()
        for data in (b"one",b"two",b"three",b"four"):
            information=publisher.publish("limits/data",data,qos=1)
            information.wait_for_publish(2)
            assert information.is_published()
        received=[]
        ready=threading.Event()
        subscriber=connect("offline",persistent=True)

        def on_message(_, __, msg):
            received.append(msg.payload)
            if len(received)>=2:
                ready.set()
        subscriber.on_message=on_message
        subscriber.loop_start()
        assert ready.wait(3)
        time.sleep(.15)
        assert received==[b"one",b"two"]
    finally:
        for client in clients:
            client.disconnect()
            client.loop_stop()
        process.terminate()
        process.wait(5)
