with open("/home/ubuntu/6G/documentation/AT19-livrable.md", "r") as f:
    content = f.read()

content = content.replace("T_{lead} \\approx 2.46$ s", "({lead} \\approx 2.46$ s)")
content = content.replace("T_{lead} = 2.46$ s", "{lead} \\approx 2.46$ s")
content = content.replace("T_{lead}$ secondes", "{lead}$ secondes")
content = content.replace("réduire T_{lead}$", "réduire {lead}$")
content = content.replace("\tc", "	c")

with open("/home/ubuntu/6G/documentation/AT19-livrable.md", "w") as f:
    f.write(content)

print("Livrable fixed 2 successfully.")
