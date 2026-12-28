import socket
import os
import hashlib
from urllib.parse import unquote

HOST = "127.0.0.1"
PORT = 8888
CACHE_DIR = "cache"

os.makedirs(CACHE_DIR, exist_ok=True)


def get_cache_file(host, port, path):
    cache_key = f"{host}:{port}{path}"
    filename = hashlib.sha256(cache_key.encode()).hexdigest()
    return os.path.join(CACHE_DIR, filename)


def parse_target(target):
    target = unquote(target.lstrip("/"))

    if "/" in target:
        host_port, path = target.split("/", 1)
        path = "/" + path
    else:
        host_port = target
        path = "/"

    if ":" in host_port:
        host, port = host_port.rsplit(":", 1)
        port = int(port)
    else:
        host = host_port
        port = 80

    return host, port, path


def handle_client(client_socket, address):
    print(f"\nConnection received from {address}")

    try:
        request = b""

        while b"\r\n\r\n" not in request:
            data = client_socket.recv(4096)

            if not data:
                break

            request += data

        if not request:
            return

        request_text = request.decode("iso-8859-1")
        request_line = request_text.split("\r\n")[0]

        print("Request:", request_line)

        parts = request_line.split()

        if len(parts) < 2:
            return

        method = parts[0]
        target = parts[1]

        if method != "GET":
            response = (
                b"HTTP/1.0 501 Not Implemented\r\n"
                b"Connection: close\r\n\r\n"
                b"Only GET requests are supported."
            )
            client_socket.sendall(response)
            return

        try:
            origin_host, origin_port, path = parse_target(target)
        except Exception:
            response = (
                b"HTTP/1.0 400 Bad Request\r\n"
                b"Connection: close\r\n\r\n"
                b"Invalid URL."
            )
            client_socket.sendall(response)
            return

        cache_file = get_cache_file(origin_host, origin_port, path)

        # Check cache
        if os.path.exists(cache_file):
            print("Cache hit:", path)

            with open(cache_file, "rb") as file:
                response = file.read()

            client_socket.sendall(response)
            return

        print("Cache miss:", path)
        print(f"Connecting to {origin_host}:{origin_port}")

        # Connect to origin web server
        with socket.create_connection(
            (origin_host, origin_port), timeout=10
        ) as server_socket:

            origin_request = (
                f"GET {path} HTTP/1.0\r\n"
                f"Host: {origin_host}\r\n"
                f"Connection: close\r\n\r\n"
            )

            server_socket.sendall(origin_request.encode())

            response = b""

            while True:
                data = server_socket.recv(4096)

                if not data:
                    break

                response += data

        # Send response to client
        client_socket.sendall(response)

        # Cache successful responses only
        if response.startswith(b"HTTP/1.0 200") or response.startswith(
            b"HTTP/1.1 200"
        ):
            with open(cache_file, "wb") as file:
                file.write(response)

            print("Response saved to cache.")

        else:
            print("Response not cached.")

    except socket.timeout:
        print("Error: Connection timed out.")

        try:
            client_socket.sendall(
                b"HTTP/1.0 504 Gateway Timeout\r\n"
                b"Connection: close\r\n\r\n"
            )
        except OSError:
            pass

    except Exception as error:
        print("Proxy error:", error)

        try:
            client_socket.sendall(
                b"HTTP/1.0 502 Bad Gateway\r\n"
                b"Connection: close\r\n\r\n"
            )
        except OSError:
            pass

    finally:
        client_socket.close()


def start_proxy():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    server.bind((HOST, PORT))
    server.listen(5)

    print(f"Proxy server running at http://{HOST}:{PORT}")
    print("Ready to serve...")

    try:
        while True:
            client_socket, address = server.accept()
            handle_client(client_socket, address)

    except KeyboardInterrupt:
        print("\nProxy server stopped.")

    finally:
        server.close()


if __name__ == "__main__":
    start_proxy()
