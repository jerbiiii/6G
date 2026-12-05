cat << 'EOF' > /home/ubuntu/at19/fix_livrable.py
with open("/home/ubuntu/6G/documentation/AT19-livrable.md", "r") as f:
    content = f.read()

content = content.replace("{lead}", "T_{lead}")
content = content.replace("\tc", "	c")

with open("/home/ubuntu/6G/documentation/AT19-livrable.md", "w") as f:
    f.write(content)

print("Livrable fixed successfully.")
EOF
python3 /home/ubuntu/at19/fix_livrable.py
