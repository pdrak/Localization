import cv2

class converts:
    def __init__(self, pin_wanted = [[0,0,"Visual"], [0,0,"Inertio"], [0,0,"Galileo"]], 
                pin_top_left = [45.196194652427316, 6.666884558391434], pin_bottom_left = [45.195504458015236, 6.667095560383308], top_left = [66, 24],
                 bottom_left = [221, 753], wanted = [2811, 2503], path = './modane_map_resized.jpg', 
                 color = [(0,0,255), (255,0,0), (0,255,0)]): #, (0, 255, 255), (255, 0, 255), (255, 255, 0)

        self.pin_wanted = pin_wanted #[latitude, longitude, FRID] # coordinates of the point I want
        self.wanted = wanted # pixel values of the point I want
        self.path = path # path of the image I wish to use. It can be './building1.png', './osm.tif' or './terrain.tif'
        self.im = cv2.imread(self.path)
        self.color = color #list of the 6 colors (one for each FRID)
        
#These are the two reference points (top and bottom left corners of the building). Please don't change them.
        self.pin_top_left = pin_top_left # [latitude, longitude] of my first reference point
        self.pin_bottom_left = pin_bottom_left # [latitude, longitude] of my second reference point
        self.top_left = top_left # pixel values of my first reference point
        self.bottom_left = bottom_left # pixel values of my second reference point

# Pixel values of my reference points in each image
    def choose_map(self):
        if self.path.endswith('./fire_station.png'):
            self.top_left = [194, 427]
            self.bottom_left = [332, 667]
            self.pin_top_left = [40.740080, -4.005907]
            self.pin_bottom_left = [40.739561, -4.005498]
        elif self.path.endswith('./collado_majaespino.png'):
            self.top_left = [101, 171]
            self.bottom_left = [23, 490]
            self.pin_top_left = [40.744060, -3.979334]
            self.pin_bottom_left = [40.742872, -3.979726]  
        elif self.path.endswith('./valdesqui.png'):
            self.top_left = [272, 257]
            self.bottom_left = [237, 458]
            self.pin_top_left = [40.804925, -3.971033]
            self.pin_bottom_left = [40.803630, -3.971353]  
        elif self.path.endswith('./la_barranca.png'):
            self.top_left = [44, 69]
            self.bottom_left = [181, 607]
            self.pin_top_left = [40.752578, -3.993937]
            self.pin_bottom_left = [40.750786, -3.993333]
        elif self.path.endswith('./modane_map_resized.jpg'):
            self.top_left = [66, 24]
            self.bottom_left = [221, 753]
            self.pin_top_left = [45.196194652427316, 6.666884558391434]
            self.pin_bottom_left = [45.195504458015236, 6.667095560383308]
        elif self.path.endswith('./certh_salvanou.png'):
            self.top_left = [72, 154]
            self.bottom_left = [9, 680]
            self.pin_top_left = [40.55800225003983, 23.021687461056768]
            self.pin_bottom_left = [40.55755157396428, 23.02160291674994]


         
        return [self.top_left, self.bottom_left, self.pin_top_left, self.pin_bottom_left] 

#Converts
    def coordinates_to_width(self): #Returns the wanted pixel value (width) given the coordinates (latitude) of the wanted point 
        width = []
        for i in range(len(self.pin_wanted)):
            width.insert(i, int(((self.pin_wanted[i][0]-self.choose_map()[2][0])*(self.choose_map()[0][1]-self.choose_map()[1][1]))/(self.choose_map()[2][0]-self.choose_map()[3][0])+self.choose_map()[0][1]))
        return width

    def coordinates_to_height(self): #Returns the wanted pixel value (height) given the coordinates (longitude) of the wanted point 
        height = []
        for i in range(len(self.pin_wanted)):
            height.insert(i, int(((self.pin_wanted[i][1]-self.choose_map()[2][1])*(self.choose_map()[0][0]-self.choose_map()[1][0]))/(self.choose_map()[2][1]-self.choose_map()[3][1])+self.choose_map()[0][0])) 
        return height

    def width_to_latitude(self): #Returns the wanted latitude given the pixel value (width) of the wanted point 
        lat = (((self.choose_map()[2][0]-self.choose_map()[3][0])*(self.wanted[1]-self.choose_map()[0][1]))/(self.choose_map()[0][1]-self.choose_map()[1][1]))+self.choose_map()[2][0]
        return lat

    def height_to_longitude(self): #Returns the the wanted longitude given the pixel value (height) of the wanted point
        long = (((self.choose_map()[2][1]-self.choose_map()[3][1])*(self.wanted[0]-self.choose_map()[0][0]))/(self.choose_map()[0][0]-self.choose_map()[1][0]))+self.choose_map()[2][1]
        return long



#Create a circle for each FR's position
    def draw_point(self):
        for i in range(len(self.pin_wanted)):
            self.im = cv2.circle(self.im, (self.coordinates_to_height()[i], self.coordinates_to_width()[i]), 8, self.color[i], -1)

        #Legend of the plot
        height, width, _ = self.im.shape
        cv2.rectangle(self.im, (width//2 -50, 0), (width//2+35, 120), (255, 255, 255), -1)
        j=15
        k=10
        for i in range(len(self.pin_wanted)):
            self.im = cv2.circle(self.im, (width//2 -40, k), 8, self.color[i], -1)
            self.im = cv2.putText(self.im, self.pin_wanted[i][2], (width//2 -30, j), fontScale = 0.6, fontFace = cv2.FONT_ITALIC , color = (0,0,0))
            j= j+20
            k= k+20

        # cv2.namedWindow('Map', cv2.WINDOW_AUTOSIZE)
        # cv2.imshow("Map", self.im)
        # cv2.waitKey(0)


'''In case you want to visualize your data without using the broker just uncomment the lines bellow and above
and add to the pin_wanted the [latitude, longitude, FRID] you wish for each FR. 

You can also change the map, by changing the path to one of these options
'./fire_station.png'
'./collado_majaespino.png'
'./valdesqui.png'
'./la_barranca.png'

'''

# emp1 = converts(pin_wanted= [[0, 0, "Visual"],
#                             [45.19567392091811, 6.667046347228574, "Inertio"],
#                             [45.19590837559429, 6.667542906092161, "Galileo"]], 
#                             path = './modane_map_resized.jpg') 
# emp1.draw_point()


'''In case you want to know the latitude and longitude of a specific point in the image just uncomment the lines bellow
and add to the wanted the [width,height] you wish.

You can also change the map, by changing the path to one of these options
'./terrain.tif'
'./osm.tif'
'./building1.png'
'''

#emp1 = converts(wanted= [1625, 1682], path = './building1.png') 
#print([emp1.width_to_latitude(), emp1.height_to_longitude()])




