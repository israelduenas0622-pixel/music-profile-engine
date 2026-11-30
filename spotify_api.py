import dotenv
import os
import sys
import hashlib
import secrets
import base64
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler,HTTPServer
import requests
import json

dotenv.load_dotenv()
client_id = os.getenv("SPOTIFY_CLIENT_ID")


if not client_id:
    print("Error: SPOTIFY_CLIENT_ID must be set in the .env file.")
    sys.exit(1)

code_verifier = secrets.token_hex(64)

def generate_code_challenge(code_verifier):
    datos = code_verifier.encode('utf-8')
    hash_resultado = hashlib.sha256(datos).digest()
    challenge  = base64.urlsafe_b64encode(hash_resultado)
    challenge_str = challenge.decode('utf-8').rstrip('=')
    return challenge_str

code_challenge = generate_code_challenge(code_verifier)
state = secrets.token_hex(32)

auth_params = {
    "client_id": client_id,
    "code_challenge": code_challenge,
    "response_type": "code",
    "redirect_uri": "http://127.0.0.1:8000/callback",
    "state": state,
    "scope": "user-library-read user-top-read",
    "code_challenge_method": "S256"

}
query_string = urllib.parse.urlencode(auth_params)
auth_url = f"https://accounts.spotify.com/authorize?{query_string}"
#webbrowser.open(auth_url)

class SpotifyCallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed_path = urllib.parse.urlsplit(self.path)
        print(f"Received callback with path: {parsed_path.path}")
        if parsed_path.path == "/callback":
            parsed_qs = urllib.parse.parse_qs(parsed_path.query,keep_blank_values=True)
            if len(parsed_qs.get("state",[])) > 1 or len(parsed_qs.get("code",[])) > 1 or len(parsed_qs.get("error",[])) > 1:
                self.send_response(400)
                self.send_header("Content-type", "text/html")
                self.end_headers()
                self.wfile.write(b"<html><body><h1>Duplicate parameters!</h1></body></html>")
                return
            received_state = parsed_qs.get("state", [None])[0]
            if received_state != state:
                self.send_response(400)
                self.send_header("Content-type", "text/html")
                self.end_headers()
                self.wfile.write(b"<html><body><h1>Invalid state parameter!</h1></body></html>")
                return
            if "error" in parsed_qs:
                self.send_response(400)
                self.send_header("Content-type", "text/html")
                self.end_headers()
                self.wfile.write(b"<html><body><h1>Authorization denied!</h1></body></html>")
                return
            received_code = parsed_qs.get("code", [None])[0]
            if not received_code:
                self.send_response(400)
                self.send_header("Content-type", "text/html")
                self.end_headers()
                self.wfile.write(b"<html><body><h1>Missing authorization code!</h1></body></html>")
                return
            self.server.authorization_code = received_code
            self.send_response(200)
            self.send_header("Content-type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html><body><h1>Authorization successful!</h1><p>You can close this window.</p></body></html>")
            print("Authorization code received successfully.")

        else:
            self.send_response(404)
            self.send_header("Content-type", "text/html")
            self.end_headers()
    def log_message(self, format, *args):
        pass
        

server = HTTPServer(('127.0.0.1', 8000), SpotifyCallbackHandler)
server.authorization_code = None

print("Server running on http://127.0.0.1:8000")

webbrowser.open(auth_url)

while server.authorization_code is None:
    server.handle_request()

server.server_close()

authorization_code = server.authorization_code
token_url = "https://accounts.spotify.com/api/token"
token_params = {
    "grant_type": "authorization_code",
    "code": authorization_code,
    "redirect_uri": auth_params["redirect_uri"],
    "client_id": client_id,
    "code_verifier": code_verifier
}

response = requests.post(token_url, data=token_params, timeout =30)
if response.status_code == 200:
    token_data = response.json()
    access_token = token_data.get("access_token")
    refresh_token = token_data.get("refresh_token")
    print("Access token received:", bool(access_token))
    print("Refresh token received:", bool(refresh_token))
    tracks_url = "https://api.spotify.com/v1/me/tracks"
    headers = {
        "Authorization": f"Bearer {access_token}"
    }
    params = {
        "limit": 50
    }

    all_tracks = []

    get_response = requests.get(tracks_url, headers=headers, params=params, timeout=30)
    while get_response.status_code == 200 and get_response.json().get("next"):
        tracks_data = get_response.json()
        all_tracks.extend(tracks_data["items"])
        print("Collected tracks:", len(all_tracks))
        print("Limit:", tracks_data.get("limit"))
        print("Next page:", tracks_data.get("next"))
        get_response = requests.get(tracks_data["next"], headers=headers, timeout=30)
    if get_response.status_code == 200:
        tracks_data = get_response.json()
        all_tracks.extend(tracks_data["items"])
        print("Collected tracks:", len(all_tracks))
        print("Limit:", tracks_data.get("limit"))
        print("Next page:", tracks_data.get("next"))
        print("Retrieved saved tracks successfully.")
        print("Total tracks:", tracks_data.get("total"))
        with open("saved_tracks.json", "w") as f:
            json.dump(all_tracks, f)
else:
    print("Failed to obtain access token. Status code:", response.status_code)
    print("Response:", response.text)

