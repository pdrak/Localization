sudo docker stop outdoor_loc
FOLDER=$(date +%Y_%m_%d_%r)
mkdir -p Dumps
sudo docker cp "outdoor_loc:/code/output" "./Dumps/$FOLDER"
sudo docker rm outdoor_loc
