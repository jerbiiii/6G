echo '=== Checking Open5GS services on vmcp ==='
ssh -o StrictHostKeyChecking=no -i /home/ubuntu/.ssh/6g-team-key.pem ubuntu@172.31.47.81 'systemctl list-units '\''open5gs-*'\'' --no-pager'
echo '=== Checking vmupf ==='
ssh -o StrictHostKeyChecking=no -i /home/ubuntu/.ssh/6g-team-key.pem ubuntu@172.31.38.166 'ip -br a'
