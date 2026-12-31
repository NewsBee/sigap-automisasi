"""Uvicorn dengan port acak dan database yang disediakan oleh pengujian."""
from contextlib import contextmanager
from threading import Thread
from time import sleep
from bii.web import create_api,listener,server_for


@contextmanager
def running(core, *, desktop=False, initialize=False):
    sock,origin=listener()
    with sock:
        srv=server_for(create_api(core,origin,local=desktop,initialize=initialize))
        thread=Thread(target=srv.run,kwargs={'sockets':[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if srv.started:break
                if not thread.is_alive():raise RuntimeError('Server uji berhenti.')
                sleep(.025)
            else:raise RuntimeError('Server uji tidak siap.')
            yield origin
        finally:
            srv.should_exit=True
            thread.join(10)
            assert not thread.is_alive()
