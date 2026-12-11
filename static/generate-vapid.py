"""Run locally once. Never publish the printed private key."""
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from base64 import urlsafe_b64encode
key=ec.generate_private_key(ec.SECP256R1())
enc=lambda data: urlsafe_b64encode(data).decode().rstrip('=')
print('VAPID_PUBLIC_KEY='+enc(key.public_key().public_bytes(Encoding.X962,PublicFormat.UncompressedPoint)))
print('VAPID_PRIVATE_KEY='+enc(key.private_numbers().private_value.to_bytes(32,'big')))
print('Keep the private key secret. Set VAPID_CONTACT to mailto: followed by your real contact email.')
