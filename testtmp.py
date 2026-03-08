import base64

# bytes → base64 text
raw = b"hello"
print(f"raw: {raw}")
encoded = base64.b64encode(raw).decode("utf-8")
encoded2 = base64.b64encode(raw)
print (f"Encoded: {encoded}")
print(f"Encode2: {encoded2}")

# base64 text → bytes
decoded = base64.b64decode(encoded)
print(f"Decoded: {decoded}")