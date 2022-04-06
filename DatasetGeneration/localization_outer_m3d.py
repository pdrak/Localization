from configargparse import ArgumentParser
import tqdm
import os
import glob
import subprocess
import errno

COMMAND = (
    "{0} --background --python {1} -- " # to orfano '--' einai giati to inner script to xrisimopoiei gia na kserei oti kaleitai ektos blender
    "--input_file {2} --output_path {3} --scans_path {4} --labels_path {5} --poses {6} "
    "--samples {7} --device_id {8} --width {9} --height {10} --fov {11} --camera {12} --dataset {13} "
    )

def mkdir(path:str):
    try:
        os.makedirs(path)
    except OSError as e:
        if e.errno != errno.EEXIST:
            raise ValueError("Invalid output path!")

if __name__ == "__main__":
    parser = ArgumentParser(description="")
    parser.add_argument("--render_script", help="path to localization_render.py", \
        default="C:\\Users\\petros.drakoulis\\Git\\Localization\\DatasetGeneration\\Blender\\localization_render.py")
    parser.add_argument("--blender", help="path to blender.exe", \
        default="C:\\Users\\petros.drakoulis\\Desktop\\blender.lnk")
    parser.add_argument("--output_path", help="path to save renderings", \
        default="D:\\Drakoulis\\Local\\Datasets\\M3D\\1LXtFkjw3qL_0")
    parser.add_argument("--dataset", help="chose in ['matterport3d']", \
        default='matterport3d')
    parser.add_argument("--scans_path", help="path to folder containing the buildings", \
        default="D:\\Drakoulis\\Local\\Datasets\\M3D\\scans")
    parser.add_argument("--labels_path", help="path to the semantic labels .json", \
        default="C:\\Users\\petros.drakoulis\\Git\\Localization\\DatasetGeneration\\M3D\\Labels360V.json")
    parser.add_argument("--poses", help="path to the poses .csv", \
        default="C:\\Users\\petros.drakoulis\\Git\\Localization\\DatasetGeneration\\M3D\\random_poses.csv")
    parser.add_argument('--width', help='Rendered images width.', default=1920, type=int)
    parser.add_argument('--height', help='Rendered images width.', default=1080, type=int)
    parser.add_argument('--fov', help='Rendering camera field of view.', default=84.0, type=float)
    parser.add_argument('--camera', help='Camera type that will be used to render content.', \
        default='perspective', choices=['spherical', 'perspective'])
    parser.add_argument("--samples", type=int, help="number of samples per rendering opperation", \
        default=64)
    parser.add_argument("--device_id", type=int, help="GPU id to use", \
        default=0)
    parser.add_argument("--mode", type=int, help="chose in [0 1]. 0=color+depth. 1=layout", \
        default=0)
    parser.add_argument("--lowram", action="store_true", default=False, help="flag to render only buildings with < 4.5M vertices, suitable for 16GB machines")
    args = parser.parse_args()
    print("\nArguments: " + str(args.__dict__))
    if args.output_path:
        mkdir(args.output_path)

    with open(os.path.join(args.output_path, "large_skipped.txt"), "a") as large_skipped_txt:
        building_folders = os.listdir(args.scans_path)
        pbar = tqdm.trange(len(building_folders))
        for i in pbar:
            building = building_folders[i]
            # if have allready created any output file of this mode for this building, skip it.
            if args.mode == 0:
                if len(glob.glob(os.path.join(args.output_path, building, "*emission*"))) \
                + len(glob.glob(os.path.join(args.output_path, building, "*depth*"))) \
                + len(glob.glob(os.path.join(args.output_path, building, "*flow*"))) \
                > 0:
                    print(building + " allready processed for this mode(" + str(args.mode) + "). Skipping...")
                    continue
            elif args.mode == 1:
                if len(glob.glob(os.path.join(args.output_path, building, "*semantic*"))) > 0:
                    print(building + " allready processed for this mode(" + str(args.mode) + "). Skipping...")
                    continue
            # if can not find .obj, skip building
            try:
                if args.mode == 0:
                    input_file = glob.glob(os.path.join(args.scans_path, building, building, "matterport_mesh", "**", "*.obj"))[0]
                elif args.mode == 1:
                    input_file = glob.glob(os.path.join(args.scans_path, building, building, "house_segmentations", "converted_layout.obj"))[0]
            except:
                print("OBJ of building " + building + " for this mode(" + str(args.mode) + ") can not be found. Skipping...")
                continue
            # vertex count check for 16/32 gb ram
            if args.lowram:
                with open(input_file, "r") as in_obj:
                    lines = in_obj.readlines()
                    vertices = len([line for line in lines if line.startswith("v ")])
                    if vertices > 4500000:
                        large_skipped_txt.write(building + "\n")
                        large_skipped_txt.flush()
                        print(building + " is too large. Skipping...")
                        continue
            
            cmd = COMMAND.format(
                args.blender,
                args.render_script,
                input_file,
                args.output_path,
                args.scans_path,
                args.labels_path,
                args.poses,
                args.samples,
                args.device_id,
                args.width,
                args.height,
                args.fov,
                args.camera,
                args.dataset
            )
            if args.mode == 0: # case color+depth+flow
                #cmd += "--raw --depth --flow"
                cmd += "--raw --depth"
            elif args.mode == 1: # case layout
                cmd += "--labels --pretty_labels"

            pbar.set_description("Building: " + input_file)
            pbar.refresh()
            process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=None, shell=True)
            output = process.communicate()
            print(output[0])