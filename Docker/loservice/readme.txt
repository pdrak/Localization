docker run -it -p 5000:5000 -p 5500:5500 atlantisproject/loservice
docker run -it -p 8080:8080 atlantisproject/deservice

****Send the room panorama:
POST a jpg/png file
to http://<loservice_host_machine_ip>:5500/panorama
with key "image".
Returns status 200 on success.

****Send Contact deservice to process the panorama:
POST a json:
{
  "Source": {
    "projectId": "BZsQU9BLBbC3SmdagFIV",
    "sceneId": "ehqzFq5j7did6oNlyQyt"
  },
  "inputs": {
    "color": "http://<loservice_host_machine_ip>:5000/panorama.jpg"
  },
  "outputs": {
    "pcloud": "http://<loservice_host_machine_ip>:5000/save/u2215point_cloud.ply",
    "mesh": "http://<loservice_host_machine_ip>:5000/save/mesh.obj",
    "depth": "http://<loservice_host_machine_ip>:5000/save/depth.png",
    "depth_exr": "http://<loservice_host_machine_ip>:5000/save/depth_map_exr.exr"
  }
}
to http://<deservice_host_machine_ip>:8080/predictions/unet
with header "Content-Type: application/json".
Note that the json must be exactly like the example apart from the <loservice_host_machine_ip>.
Returns status 200 on success.

****Send arguments to service (optional):
POST an args.txt file
to http://<loservice_host_machine_ip>:5500/args
with key "in_file".
Returns status 200 on success.

****Send Send the query image:
POST a jpg/png file
to http://<loservice_host_machine_ip>:5500/query
with key "image".
Returns a json file with the camera RT and a png rendered from the suggested position. 
