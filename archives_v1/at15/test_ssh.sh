echo '=== Checking ip.txt on main VM ==='
cat /home/ubuntu/6G/ip.txt
echo '=== Testing SSH to vmran from main VM ==='
ssh -o StrictHostKeyChecking=no -i /home/ubuntu/.ssh/6g-team-key.pem ubuntu@172.31.34.222 'hostname && ip -br a'
