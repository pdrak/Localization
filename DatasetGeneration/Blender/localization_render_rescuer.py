import bpy
import math
import sys
import argparse
import os
import numpy

# returns an itterator to 6-tupples (building_hash, in_building_count, g_translation(m), euler_yaw(radians[0,2*pi]), relative_translation(m), camera_translation(m))
def get_rendering_targets_generator(poses_file, scans_folder):
    with open(poses_file, "r") as poses_csv:
        lines = poses_csv.readlines()
        for line in lines[1:]:
            # coordinates are x , y , z
            relative_translation = numpy.array([\
                float(line.split(",")[1]),\
                float(line.split(",")[2]),\
                float(line.split(",")[3])])
            euler_yaw = numpy.array(float(line.split(",")[4]))
            yield (euler_yaw, relative_translation)

def get_dataset(dataset):
    if dataset == 'matterport3d':
        return matterport3d.Matterport3D()
    else:
        print("!!! - Erroneous dataset selection.")
         
def init_script():
    arguments_vector = sys.argv
    in_blender = False
    if "--" not in arguments_vector: # running from inside blender
        arguments_vector = []  # as if no args are passed
        module_path = bpy.context.space_data.text.filepath # all modules in same path as the script
        os.chdir(os.path.dirname(module_path))
        in_blender = True
    else: # running as cli-like background blender script
        arguments_vector = arguments_vector[arguments_vector.index("--") + 1:]# get all args after "--"
        module_path = os.path.abspath(__file__) # all modules in same path as the script
    return arguments_vector, module_path, in_blender

def import_modules(module_path, verbose):
    if verbose:
        print("Adding module path: %s" % module_path)
    sys.path.append(os.path.dirname(module_path))
    import deleters
    import engine
    import colour
    import semantics
    import matterport3d
    import imp # force a reload
    imp.reload(deleters)
    imp.reload(engine)
    imp.reload(colour)
    imp.reload(semantics)
    imp.reload(matterport3d)
    
def print_arguments(args):
    print("Supplied arguments:")
    for arg in vars(args):
        print("\t", arg, ":", getattr(args, arg))
    if len(unknown) > 0:
        print("Unknown arguments:")
        for arg in unknown:
            print("\t", arg,)
    print("Current working directory : %s" % os.getcwd())
    print("Bleder data filepath : %s" % bpy.data.filepath)
            
def parse_arguments(args):
    parser = argparse.ArgumentParser()
    parser.add_argument('-v','--verbose', help='Log script flow details.', default=False, action='store_true')
    parser.add_argument('--input_file', help='File containing the 3D scene to be imported', \
        default="D:\\dimpattas\\rescuer_point_cloud\\iPadscans\\0\\scans\\textured.obj")
        #default="D:\\Drakoulis\\Local\\Datasets\\M3D\\scans\\1LXtFkjw3qL\\1LXtFkjw3qL\\matterport_mesh\\b94039b4eb8947bdb9ff5719d9173eae\\b94039b4eb8947bdb9ff5719d9173eae.obj")
    parser.add_argument('--output_path', help='The path where the rendered output will be saved at.',\
        default="D:\\dimpattas\\rescuer_point_cloud\\iPadscans\\0\\renders")
        #default="D:\\Drakoulis\\Local\\Datasets\\M3D\\1LXtFkjw3qL_0")
    parser.add_argument('--scans_path', help='',\
        default="D:\\dimpattas\\rescuer_point_cloud\\iPadscans\\0\\scans")
        #default="D:\\Drakoulis\\Local\\Datasets\\M3D\\scans")
    parser.add_argument('--poses', help='File containing the poses to render',\
        default="D:\\dimpattas\\rescuer_point_cloud\\iPadscans\\0\\poses_picked.csv")
        #default="D:\\Drakoulis\\Local\\Datasets\\M3D\\random_poses.csv")
    parser.add_argument('--dataset', help='Which dataset this sample belongs to.', \
        default='matterport3d', \
        choices=['matterport3d'])
    parser.add_argument('--samples', help='Number of samples to be used when ray-tracing.', type=int, default=64)
    parser.add_argument('--emission', help='Light emission value.', type=float, default=255.0)
    parser.add_argument('--device_type', help='Compute device.', default='GPU', choices=['CPU', 'GPU'])
    parser.add_argument('--device_id', help='Compute device ID.', default=0)
    parser.add_argument('--width', help='Rendered images width.', default=1024, type=int)
    parser.add_argument('--height', help='Rendered images width.', default=512, type=int)
    parser.add_argument('--fov', help='Rendering camera field of view.', default=84.0, type=float)
    primary_render_group = parser.add_mutually_exclusive_group()
    primary_render_group.add_argument('-r','--raw', help='Render and save emission image.', default=True, action='store_true')
    parser.add_argument('-d','--depth', help='Render and save depth map.', default=True, action='store_true')
    parser.add_argument('-l','--labels', help='Render and save label map.', default=False, action='store_true')
    parser.add_argument('-f','--flow', help='Render and save optical flow map.', default=False, action='store_true')
    primary_render_group.add_argument('-n','--normals', help='Render and save rendered normals.', default=False, action='store_true')
    parser.add_argument('--normal_map', help='Render and save normal map.', default=False, action='store_true')
    parser.add_argument('--positions', help='Position types to render, accepts one of [center, right, left, up, down].', \
        default='center', choices=['center', 'right', 'left', 'up', 'down'], nargs='*')
    parser.add_argument('--angles', help='Rotation angles around the vertical axis to render at.', \
        default=[], nargs='*', type=int) # called like: --angles 0 90 180 270
    parser.add_argument('--camera', help='Camera type that will be used to render content.', \
        default='spherical', choices=['spherical', 'perspective'])
    return parser.parse_known_args(args)
    
if __name__ == "__main__":
    arguments_vector, module_path, in_blender = init_script()    
    args, unknown = parse_arguments(arguments_vector)
    if args.verbose:
        print_arguments(args)
    import_modules(module_path, args.verbose)
    import deleters
    import engine
    import colour
    import semantics
    import matterport3d
    
    deleters.delete_all()
    deleters.delete_materials()

    dataset = get_dataset(args.dataset)
    dataset.import_model(args.input_file)        
    base_filename = args.input_file.split("\\")[-4]

    render_engine = engine.Cycles28(args.device_type, args.device_id,
                                    args.samples, args.depth, args.normals or args.normal_map,
                                    args.labels, args.raw, args.flow,
                                    )
    nodes, links, compositor = render_engine.get_scene_nodes()

    output_nodes = []

    if os.path.isdir(args.output_path) and not os.path.exists(args.output_path):
        os.mkdir(args.output_path)

    if args.depth:        
        depth_out = dataset.get_depth_output(args.output_path, base_filename, \
            nodes, links, compositor)
        output_nodes.append(engine.OutputNode(depth_out, base_filename, 'depth'))
    if args.normals:
        normals_out = dataset.get_normals_output(args.output_path, base_filename, \
            nodes, links, compositor)
        output_nodes.append(engine.OutputNode(normals_out, base_filename, 'normals'))        
    if args.raw:
        emission_out = dataset.get_emission_output(args.output_path, base_filename, \
            nodes, links, compositor)
        output_nodes.append(engine.OutputNode(emission_out, base_filename, 'emission'))
    if args.normal_map:
        normal_map_out = dataset.get_normal_map_output(args.output_path, base_filename, \
            nodes, links, compositor)
        output_nodes.append(engine.OutputNode(normal_map_out, base_filename, 'normal_map'))
    
    if in_blender: print("Running from inside blender!")
    else: print("Running outside blender!")
    
    ### WITH KEYFRAMES
    camera_pos_index = 0
    it = get_rendering_targets_generator(args.poses, args.scans_path)
    for target in it:
        camera = render_engine.get_camera(args.camera, args.width, args.height, args.fov)
        dataset.set_render_settings()
        camera.rotation_mode = "XYZ"
        
        bpy.context.scene.frame_set(0)
        camera.location = target[1]
        camera.rotation_euler = (0.0, float(target[0]), 0.0) #pitch , yaw , roll
        camera.keyframe_insert('location',group="LocRot")
        camera.keyframe_insert('rotation_euler',group="LocRot")
        
        bpy.context.scene.camera = camera
        for node in output_nodes:                
            node.prepare_render(\
                index = camera_pos_index,
                camera_type = "",
                position_type = "",
                degrees = 0)
        bpy.context.scene.frame_set(0)
        bpy.ops.render.render(write_still=True)
        
        #print(f'Rendered {target}')
        camera_pos_index += 1     
        #if camera_pos_index >= 2: break