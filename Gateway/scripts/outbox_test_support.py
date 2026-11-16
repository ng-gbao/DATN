"""Private TLS byte relay used only by bounded reliability tests."""
import select
import socket
import threading

class Relay:
    """Opaque TLS byte relay; no decryption, firewall changes or server outage."""
    def __init__(self, target_port=8884):
        self.target_port = target_port
        self.enabled = True
        self.drop_responses = False
        self.stopped = threading.Event()
        self.sockets = set()
        self.lock = threading.Lock()
        self.listener = socket.socket()
        self.listener.bind(('127.0.0.1',0)); self.listener.listen(4); self.listener.settimeout(.2)
        self.port = self.listener.getsockname()[1]
        self.thread = threading.Thread(target=self.accept,daemon=True); self.thread.start()

    def accept(self):
        while not self.stopped.is_set():
            try: downstream,_ = self.listener.accept()
            except (TimeoutError,OSError): continue
            if not self.enabled:
                downstream.close(); continue
            upstream = socket.create_connection(('127.0.0.1',self.target_port),timeout=3)
            with self.lock: self.sockets.update((downstream,upstream))
            threading.Thread(target=self.pump,args=(downstream,upstream),daemon=True).start()

    def pump(self,downstream,upstream):
        try:
            while self.enabled and not self.stopped.is_set():
                readable,_,_ = select.select([downstream,upstream],[],[],.2)
                for source in readable:
                    data = source.recv(65536)
                    if not data: return
                    if source is upstream and self.drop_responses: continue
                    (downstream if source is upstream else upstream).sendall(data)
        except OSError: pass
        finally:
            with self.lock:
                self.sockets.discard(downstream);self.sockets.discard(upstream)
            downstream.close();upstream.close()

    def offline(self):
        self.enabled = False
        with self.lock:
            for sock in list(self.sockets):
                try:sock.shutdown(socket.SHUT_RDWR)
                except OSError:pass

    def close(self):
        self.offline();self.stopped.set();self.listener.close();self.thread.join(2)
