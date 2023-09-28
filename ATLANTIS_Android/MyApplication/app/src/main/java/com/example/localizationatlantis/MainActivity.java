package com.example.localizationatlantis;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.net.Uri;
import android.os.AsyncTask;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.ParcelFileDescriptor;
import android.provider.MediaStore;
import android.provider.Settings;
import android.util.Log;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.RequiresApi;
import androidx.appcompat.app.AppCompatActivity;
import androidx.core.app.ActivityCompat;

import com.android.volley.RequestQueue;
import com.android.volley.Response;
import com.android.volley.VolleyError;
import com.android.volley.toolbox.ImageRequest;
import com.android.volley.toolbox.Volley;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.DataOutputStream;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.io.OutputStreamWriter;
import java.io.Writer;
import java.net.HttpURLConnection;
import java.net.URL;


public class MainActivity extends AppCompatActivity {

    private static final int SECOND_ACTIVITY_REQUEST_CODE = 1;
    Button buttonSendJSON,buttonOpenCamera;
    EditText deService,loService,loPort,isPort,dePort;
    String isURLString,filepath,isPortString;
    private Intent requestFileIntent;
    private ParcelFileDescriptor inputPFD;
    JSONObject json = new JSONObject();
    JSONObject source = new JSONObject();
    JSONObject inputs = new JSONObject();
    JSONObject outputs = new JSONObject();
    private Bitmap mBitmapCerth, mBitmapAtlantis = null;
    private ImageView mImageViewCerth, mImageViewAtlantis;


    @RequiresApi(api = Build.VERSION_CODES.R)
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.buttons_layout);

        getSupportActionBar().hide();

        //This Intent is used to request an image file from another program
        requestFileIntent = new Intent(Intent.ACTION_PICK);
        requestFileIntent.setType("image/jpg");

        buttonSendJSON = (Button)findViewById(R.id.button_send_JSON);
        buttonOpenCamera = (Button)findViewById(R.id.button_open_camera);

        //The 2 services are separate, and might be in 2 different IPs
        deService = (EditText)findViewById(R.id.deService);
        loService = (EditText)findViewById(R.id.loService);

        //the loservice runs an imageserver(isPort) that the deservice communicates with
        loPort = (EditText)findViewById(R.id.portLO);
        isPort = (EditText)findViewById(R.id.portImage);
        dePort = (EditText)findViewById(R.id.portDE);

        buttonSendJSON.setOnClickListener(handler);
        buttonOpenCamera.setOnClickListener(handler);

        //I found this is necessary in order to read files such as args.txt from Internal_storage
        ActivityCompat.requestPermissions( this,
                new String[]{
                        Manifest.permission.READ_EXTERNAL_STORAGE,
                        Manifest.permission.MANAGE_EXTERNAL_STORAGE
                }, 1
        );
        if (Environment.isExternalStorageManager()) {
            //todo when permission is granted
        } else {
            //request for the permission
            Intent intent = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION);
            Uri uri = Uri.fromParts("package", getPackageName(), null);
            intent.setData(uri);
            startActivity(intent);
        }
        try {
            mBitmapCerth = BitmapFactory.decodeStream(getAssets().open("certh.png"));
            mBitmapAtlantis = BitmapFactory.decodeStream(getAssets().open("atlantis.png"));
        } catch (IOException e) {
            e.printStackTrace();
        }
        mImageViewCerth = findViewById(R.id.imageViewCERTH);
        mImageViewCerth.setImageBitmap(mBitmapCerth);
        mImageViewAtlantis = findViewById(R.id.imageViewAtlantis);
        mImageViewAtlantis.setImageBitmap(mBitmapAtlantis);

    }

    View.OnClickListener handler = new View.OnClickListener(){

        public void onClick(View v) {

            //When this button is pressed, another app will appear in order to select the 360 panorama that user wishes to create a 3D point cloud from
            if(v==buttonSendJSON){
                showToast("Select 360 image");
                requestFile();
            }

            //When this button is pressed go to CameraActivity, which opens the camera in order to capture a perspective image
            //Along with the intent some value such as loservice IP and port are passed in order to be used by the CameraActivity
            if(v==buttonOpenCamera){
                Intent intentMain = new Intent(MainActivity.this ,
                        CameraActivity.class);
                intentMain.putExtra(Intent.EXTRA_TEXT, loService.getText().toString() + ":" + loPort.getText().toString());
                startActivityForResult(intentMain, SECOND_ACTIVITY_REQUEST_CODE);
            }
        }
    };

    //This function simply requests an image file from another app, when completed onActivityResult is being called.
    protected void requestFile() {
        startActivityForResult(requestFileIntent, 0);
    }

    //onActivityResult is being called on 2 occasions,1) where returning with image file from another app
    // and 2) when returning from CameraActivity with json response that holds the camera's pose
    @SuppressLint("SetTextI18n")
    @Override
    public void onActivityResult(int requestCode, int resultCode,
                                 Intent returnIntent) {
        //This if is for when returning from CameraActivity
        if (requestCode == SECOND_ACTIVITY_REQUEST_CODE) {
            if (resultCode == RESULT_OK) {

                // get String data from Intent, This hold the json response
                String returnString = returnIntent.getStringExtra(Intent.EXTRA_TEXT);

                try {
                    JSONObject jsonObj = new JSONObject(returnString);
                    TextView translation = (TextView) findViewById(R.id.textView7);
                    TextView rotation = (TextView) findViewById(R.id.textView8);

                    translation.setText("dx:\t"+jsonObj.getString("Delta-x").trim().substring(0,jsonObj.getString("Delta-x").trim().indexOf(".")+3) + " m"
                            + "\ndy:\t"+jsonObj.getString("Delta-y").trim().substring(0,jsonObj.getString("Delta-y").trim().indexOf(".")+3) + " m"
                            + "\ndz:\t"+jsonObj.getString("Delta-z").trim().substring(0,jsonObj.getString("Delta-z").trim().indexOf(".")+3) + " m");
                    translation.setTextColor(Color.parseColor("#3608F7"));

                    rotation.setText("yaw:\t"+jsonObj.getString("yaw").trim().substring(0,jsonObj.getString("yaw").trim().indexOf(".")+3) + " rad" +
                    "\npitch:\t"+jsonObj.getString("pitch").trim().substring(0,jsonObj.getString("pitch").trim().indexOf(".")+3) + " rad" +
                    "\nroll:\t"+jsonObj.getString("roll").trim().substring(0,jsonObj.getString("roll").trim().indexOf(".")+3) + " rad");
                    rotation.setTextColor(Color.parseColor("#E21D42"));


                } catch (JSONException e) {
                    e.printStackTrace();
                }
                get_img();
            }
        //Else is called when returning with the 360 panorama image
        } else {
            // If the selection didn't work
            super.onActivityResult(requestCode, resultCode, returnIntent);
            if (resultCode != RESULT_OK) {
                // Exit without doing anything else
                return;
            } else {
                // Get the file's content URI from the incoming Intent
                Uri returnUri = returnIntent.getData();
                /*
                 * Try to open the file for "read" access using the
                 * returned URI. If the file isn't found, write to the
                 * error log and return.
                 */
                filepath = getRealPathFromURI(this, returnUri);

                try {
                    /*
                     * Get the content resolver instance for this context, and use it
                     * to get a ParcelFileDescriptor for the file.
                     */
                    inputPFD = getContentResolver().openFileDescriptor(returnUri, "r");
                } catch (FileNotFoundException e) {
                    e.printStackTrace();
                    Log.e("MainActivity", "File not found.");
                    return;
                }
                // If everything went well then call async to send http requests to server

                AsyncT asyncT = new AsyncT();
                asyncT.execute();
            }
        }
    }

    // 1) firstly postImage() is send to the loservice in order to save the image locally
    // 2) writeJSON() writes a json based on the IPs and Ports given
    // This Json is necessary in order to start the deservice
    // 3) sendJson() sends a post request with the json in order to start the deservice
    // The 360 panorama is first send to loservice, because deservice is going to request it from the loservice
    class AsyncT extends AsyncTask<String, Void , String> {
        @Override
        protected String doInBackground(String... params) {

            try{
                postImage();
                writeJSON();
            } catch (JSONException e) {
                e.printStackTrace();
            } catch (Exception e) {
                e.printStackTrace();
            }
            sendJson();
            return null;
        }

        //inputPFD holds the 360 panorama
        //Sends a post request to the loservice in order to save the 360 locally
        public void postImage() throws Exception{
            showToast("Sending 360");
            HttpURLConnection connection = null;
            DataOutputStream outputStream = null;
            InputStream inputStream = null;

            String twoHyphens = "--";
            String boundary =  "*****"+Long.toString(System.currentTimeMillis())+"*****";
            String lineEnd = "\r\n";

            int bytesRead, bytesAvailable, bufferSize;
            byte[] buffer;
            int maxBufferSize = 4*4000*3000;

            String fileField = "image";

            String[] q = filepath.split("/");
            int idx = q.length - 1;

            URL url = new URL("http://" + loService.getText().toString() + ":" + loPort.getText().toString() + "/panorama");

            connection = (HttpURLConnection) url.openConnection();

            connection.setDoInput(true);
            connection.setDoOutput(true);
            connection.setUseCaches(false);
            connection.setDoInput(true);

            connection.setRequestMethod("POST");
            connection.setRequestProperty("Connection", "Keep-Alive");
//            connection.setRequestProperty("User-Agent", "Android Multipart HTTP Client 1.0");
            connection.setRequestProperty("Content-Type", "multipart/form-data; boundary="+boundary);
//            connection.setRequestProperty("Authorization", "<insert your own Authorization e.g. Basic YWNjX>");

            outputStream = new DataOutputStream(connection.getOutputStream());

            outputStream.writeBytes(twoHyphens + boundary + lineEnd);
            outputStream.writeBytes("Content-Disposition: form-data; name=\"" + fileField + "\"; filename=\"" + q[idx] +"\"" + lineEnd);
            outputStream.writeBytes("Content-Type: image/jpeg" + lineEnd);
            outputStream.writeBytes("Content-Transfer-Encoding: binary" + lineEnd);
            outputStream.writeBytes(lineEnd);


            //Here the 360 panorama is being written out to outputStream
            FileInputStream fileoutputStream = new FileInputStream(inputPFD.getFileDescriptor());

            bytesAvailable = fileoutputStream.available();
            bufferSize = Math.min(bytesAvailable, maxBufferSize);
            buffer = new byte[bufferSize];

            bytesRead = fileoutputStream.read(buffer, 0, bufferSize);
            while(bytesRead > 0) {
                outputStream.write(buffer, 0, bufferSize);
                bytesAvailable = fileoutputStream.available();
                bufferSize = Math.min(bytesAvailable, maxBufferSize);
                bytesRead = fileoutputStream.read(buffer, 0, bufferSize);
            }

            outputStream.writeBytes(lineEnd);
            outputStream.writeBytes(twoHyphens + boundary + twoHyphens + lineEnd);

            inputStream = connection.getInputStream();

            int status = connection.getResponseCode();
            String s = String.valueOf(status);

            //Here we are reading the response
            if (status == HttpURLConnection.HTTP_OK) {
                BufferedReader in = new BufferedReader(new InputStreamReader(connection.getInputStream()));
                StringBuffer response = new StringBuffer();
                String inputLine;

                while ((inputLine = in.readLine()) != null) {
                    response.append(inputLine);
                }

                inputStream.close();
                connection.disconnect();
                fileoutputStream.close();
                outputStream.flush();
                outputStream.close();

                showToast("Sending image Success");
            }else{
                showToast("Sending image Failed");
            }
        }

        public void writeJSON() throws JSONException {
            isURLString = loService.getText().toString();
            isPortString = isPort.getText().toString();

            source.put("projectId", "BZsQU9BLBbC3SmdagFIV");
            source.put("sceneId", "ehqzFq5j7did6oNlyQyt");
            inputs.put("color","http://" + isURLString + ":" + isPortString + "/panorama.jpg");
            outputs.put("pcloud", "http://" + isURLString + ":" + isPortString + "/save/point_cloud.ply" );
            outputs.put("mesh", "http://" + isURLString + ":" + isPortString + "/save/mesh.obj");
            outputs.put("depth", "http:/" + isURLString + ":" + isPortString + "/save/depth.png");
            outputs.put("depth_exr", "http://" + isURLString + ":" + isPortString + "/save/depth_map_exr.exr");
            json.put("Source",source);
            json.put("inputs",inputs);
            json.put("outputs",outputs);
            //Log.d("Debugg", "" + json.toString());
        }

        public void sendJson(){
            HttpURLConnection urlConnection = null;
            String data = "";
            try {
                showToast("Running Depth Estimation Service");
                URL url = new URL("http://" + deService.getText().toString() + ":" + dePort.getText().toString() + "/predictions/unet");
                urlConnection = (HttpURLConnection) url.openConnection();

                urlConnection.setRequestMethod("POST");
                urlConnection.setRequestProperty("Content-Type", "application/json");
                urlConnection.setDoOutput(true);

                Writer writer = new BufferedWriter(new OutputStreamWriter(urlConnection.getOutputStream()));
                writer.write(json.toString());
                writer.close();

                InputStream in;
                int status = urlConnection.getResponseCode();

                if (status == HttpURLConnection.HTTP_OK)  {
                    in = urlConnection.getInputStream();
                    showToast("Point Cloud has been created");
                }
                else  {
                    in = urlConnection.getErrorStream();
                    showToast("Communication with DEService Failed");
                }
                InputStreamReader inputStreamReader = new InputStreamReader(in);

                int inputStreamData = inputStreamReader.read();
                while (inputStreamData != -1) {
                    char current = (char) inputStreamData;
                    inputStreamData = inputStreamReader.read();
                    data += current;
                }

            } catch (IOException e) {
                e.printStackTrace();
            } finally {
                if (urlConnection != null) {
                    urlConnection.disconnect();
                }
            }
        }

        @Override
        protected void onPostExecute(String s) {
            super.onPostExecute(s);
        }
    }

    // When returning from CameraActivity with the suggested Camera pose,
    // This function sends a GET request in order to receive an image of what the camera sees in the 3D point cloud,
    // this helps the user to verify whether or not localization was successful
    // In this function this image is being displayed on an image button and also saved locally.
    Void get_img(){
        String githubEndpoint = "http://" + loService.getText().toString() + ":5500/best";
        RequestQueue requestQueue;
        ImageButton imageButton;
        imageButton = (ImageButton) findViewById(R.id.imageButton);
        ImageRequest request = new ImageRequest(githubEndpoint,
                new Response.Listener<Bitmap>() {
                    @Override
                    public void onResponse(Bitmap bitmap) {
                        imageButton.setImageBitmap(bitmap);
                        boolean saved;
                        OutputStream fos;

                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                            ContentResolver resolver = MainActivity.this.getContentResolver();
                            ContentValues contentValues = new ContentValues();
                            contentValues.put(MediaStore.MediaColumns.DISPLAY_NAME, "best");
                            contentValues.put(MediaStore.MediaColumns.MIME_TYPE, "image/png");
                            contentValues.put(MediaStore.MediaColumns.RELATIVE_PATH, "DCIM/");
                            Uri imageUri = resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, contentValues);
                            try {
                                fos = resolver.openOutputStream(imageUri);
                                saved = bitmap.compress(Bitmap.CompressFormat.PNG, 100, fos);
                                fos.flush();
                                fos.close();
                            } catch (FileNotFoundException e) {
                                e.printStackTrace();
                            } catch (IOException e) {
                                e.printStackTrace();
                            }
                        } else {
                            String imagesDir = Environment.getExternalStoragePublicDirectory(
                                    Environment.DIRECTORY_DCIM).toString() + File.separator;

                            File file = new File(imagesDir);

                            if (!file.exists()) {
                                file.mkdir();
                            }

                            File image = new File(imagesDir, "best" + ".png");
                            try {
                                fos = new FileOutputStream(image);
                            } catch (FileNotFoundException e) {
                                e.printStackTrace();
                            }
                        }
                    }
                }, 0, 0, null,
                new Response.ErrorListener() {
                    public void onErrorResponse(VolleyError error) {
                        //mImageView.setImageResource(R.drawable.image_load_error);
                    }
                });
        // Access the RequestQueue through your singleton class.
        requestQueue = Volley.newRequestQueue(MainActivity.this);
        requestQueue.add(request);
        return null;
    }

    private void showToast(final String text) {
        final Activity activity = this;
        if (activity != null) {
            activity.runOnUiThread(new Runnable() {
                @Override
                public void run() {
                    Toast.makeText(activity, text, Toast.LENGTH_SHORT).show();
                }
            });
        }
    }


    public String getRealPathFromURI(Context context, Uri contentUri) {
        Cursor cursor = null;
        try {
            String[] proj = { MediaStore.Images.Media.DATA };
            cursor = context.getContentResolver().query(contentUri,  proj, null, null, null);
            int column_index = cursor.getColumnIndexOrThrow(MediaStore.Images.Media.DATA);
            cursor.moveToFirst();
            return cursor.getString(column_index);
        } finally {
            if (cursor != null) {
                cursor.close();
            }
        }
    }
}

