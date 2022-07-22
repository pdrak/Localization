from multiprocessing.connection import wait
import subprocess
from configargparse import ArgumentParser
from fastapi import FastAPI, File, Header, Request, UploadFile
import uvicorn
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, FileResponse

app = FastAPI()

@app.get("/best")
def nothing():
    return FileResponse("best.png")

@app.post("/args")
async def post_endpoint(in_file: UploadFile=File(...)):
    with open("args.txt", 'wb') as out_file:
        content = await in_file.read()  # async read
        out_file.write(content)  # async write
    return {"saved the args.txt"}

@app.post("/panorama")
async def create_panorama(request: Request, image: UploadFile=File(...)):
    #imageserver = ".\\panorama_server.py"
    #cmd = ("C:\\venv\\Servers\\Scripts\\activate.bat && cd C:\\Users\\dim.pattas\\Python_code\\Visual_Studio_Code\\fastapi &&\
    #    python " + imageserver + " C:\\Users\\dim.pattas\\Python_code\\Visual_Studio_Code\\fastapi\\panorama.jpg")
    
    with open("panorama.jpg", 'wb') as out_file:
        content = await image.read()  # async read
        out_file.write(content)  # async write
    return {"message: nice files"}

@app.post("/query")
async def create_panorama(request: Request, image: UploadFile=File(...)):
    with open("query.jpg", 'wb') as out_file:
        content = await image.read()  # async read
        out_file.write(content)  # async write
    with open("args.txt") as text_file:
        lines = text_file.readlines()
    arguments_all = ""
    for k in lines:
        k = k.strip()
        if k[0] == "/":
            continue
        for j in k:
            arguments_all += j
        arguments_all += " "
    cmd = ("python pccl_per_func.py " + arguments_all)
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=None, shell=True).wait()
    with open("best.csv") as best:
        best_lines = best.readlines()
    dictionary = {"Delta-x" : best_lines[0], "Delta-y" : best_lines[1], "Delta-z" : best_lines[2], "yaw" : best_lines[3], "pitch" : best_lines[4], "roll" : best_lines[5], "loss" : best_lines[6]}
    json_compatible_item_data = jsonable_encoder(dictionary)
    return JSONResponse(content=json_compatible_item_data)

#First initiate a subprocess which runs the imageServer, deservice is going to communicate with this server
#Then start this orchstrator server
#If it not being done this way, then there might be pipeline problem such as deservice trying to communicate with the imageServer which is not running yet
if __name__ == "__main__":
    cmd = ("python panorama_server.py panorama.jpg")
    process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=None, shell=True)

    uvicorn.run(
    "orchestrator:app",
    host="0.0.0.0",
    port=5500
)
    



