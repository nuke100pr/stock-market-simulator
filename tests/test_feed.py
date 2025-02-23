import socket, struct, subprocess, time, unittest, select


class Feed(unittest.TestCase):
    def test_frames(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            addr = s.getsockname()
        proc = subprocess.Popen(
            ["build/feed", str(addr[1])], stdout=subprocess.PIPE, bufsize=0
        )
        try:
            for _ in range(50):
                try:
                    conn = socket.create_connection(addr, timeout=1)
                    break
                except ConnectionRefusedError:
                    time.sleep(0.02)
            with conn:
                frame = struct.pack("!BBHIQQQ", 1, 1, 32, 2, 3, 4, 500)
                conn.sendall(frame[:9])
                self.assertFalse(select.select([proc.stdout], [], [], 0.03)[0])
                conn.sendall(frame[9:] + frame)
                for _ in range(2):
                    self.assertTrue(select.select([proc.stdout], [], [], 1)[0])
                    self.assertEqual(proc.stdout.readline(), b"2 3 4 500\n")
                conn.sendall(bytes(32))
                self.assertEqual(conn.recv(1), b"")
        finally:
            proc.terminate()
            proc.wait()
            proc.stdout.close()
