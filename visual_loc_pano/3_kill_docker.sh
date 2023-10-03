################################
### CERTH Drakoulis, Karavarsamis
################################

sudo docker cp visual_loc_pano:/tmp/stella_vslam/build/map.msg map.msg
#sudo docker cp visual_loc_pano:/home/rescuer/Desktop/visual_loc_pano/local_points.txt local_points.txt

sudo docker stop visual_loc_pano
sudo docker rm visual_loc_pano
