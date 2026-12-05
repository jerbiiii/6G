echo '=== Checking existing UERANSIM config & UEs ==='
ssh -o StrictHostKeyChecking=no -i /home/ubuntu/.ssh/6g-team-key.pem ubuntu@172.31.34.222 'ls -la ~/UERANSIM/config/'
ssh -o StrictHostKeyChecking=no -i /home/ubuntu/.ssh/6g-team-key.pem ubuntu@172.31.34.222 'cat ~/UERANSIM/config/open5gs-gnb.yaml'
