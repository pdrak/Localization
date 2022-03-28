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
import android.net.Uri;
import android.os.AsyncTask;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.ParcelFileDescriptor;
import android.provider.MediaStore;
import android.util.Log;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageButton;
import android.widget.TextView;
import android.widget.Toast;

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
    EditText deService,loService,imageServer,loPort,isPort,dePort;
    String deURL,isURLString,filepath,loPortString,isPortString;
    private Intent requestFileIntent;
    private ParcelFileDescriptor inputPFD;
    JSONObject json = new JSONObject();
    JSONObject source = new JSONObject();
    JSONObject inputs = new JSONObject();
    JSONObject outputs = new JSONObject();
    int flat_panorama = 0;



    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.buttons_layout);

        requestFileIntent = new Intent(Intent.ACTION_PICK);
        requestFileIntent.setType("image/jpg");

        buttonSendJSON = (Button)findViewById(R.id.button_send_JSON);
        buttonOpenCamera = (Button)findViewById(R.id.button_open_camera);

        deService = (EditText)findViewById(R.id.deService);
        loService = (EditText)findViewById(R.id.loService);


        loPort = (EditText)findViewById(R.id.portLO);
        isPort = (EditText)findViewById(R.id.portImage);
        dePort = (EditText)findViewById(R.id.portDE);

        buttonSendJSON.setOnClickListener(handler);
        buttonOpenCamera.setOnClickListener(handler);

        ActivityCompat.requestPermissions( this,
                new String[]{
                        Manifest.permission.READ_EXTERNAL_STORAGE,
                        Manifest.permission.MANAGE_EXTERNAL_STORAGE
                }, 1
        );
    }

    View.OnClickListener handler = new View.OnClickListener(){

        public void onClick(View v) {

            if(v==buttonOpenCamera){
                // doStuff
                Intent intentMain = new Intent(MainActivity.this ,
                        CameraActivity.class);
                intentMain.putExtra(Intent.EXTRA_TEXT, loService.getText().toString() + ":" + loPort.getText().toString());
                startActivityForResult(intentMain, SECOND_ACTIVITY_REQUEST_CODE);

            }

            if(v==buttonSendJSON){
                showToast("Select 360 image");
                requestFile();

            }
        }
    };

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


    public void writeJSON() throws JSONException {
        String[] filenameString = filepath.split("/");
        int idx = filenameString.length - 1;
        isURLString = loService.getText().toString();
        isPortString = isPort.getText().toString();
        //isURLString = "195.251.117.103:5000";

        source.put("projectId", "BZsQU9BLBbC3SmdagFIV");
        source.put("sceneId", "ehqzFq5j7did6oNlyQyt");
        inputs.put("color","http://" + isURLString + ":" + isPortString + "/panorama.jpg");
        outputs.put("pcloud", "http://" + isURLString + ":" + isPortString + "/save/u2215point_cloud.ply" );
        outputs.put("mesh", "http://" + isURLString + ":" + isPortString + "/save/mesh.obj");
        outputs.put("depth", "http:/" + isURLString + ":" + isPortString + "/save/depth.png");
        outputs.put("depth_exr", "http://" + isURLString + ":" + isPortString + "/save/depth_map_exr.exr");
        json.put("Source",source);
        json.put("inputs",inputs);
        json.put("outputs",outputs);
        Log.d("Debugg", "" + json.toString());
    }



    class AsyncT extends AsyncTask<String, Void , String> {
        @Override
        protected String doInBackground(String... params) {


            try{
                postImage();
            } catch(Exception e){

            }
            try {
                writeJSON();
            } catch (JSONException e) {
                e.printStackTrace();

            }

            sendJson();

            return null;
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
                //urlConnection.setFixedLengthStreamingMode(10000);

                Writer writer = new BufferedWriter(new OutputStreamWriter(urlConnection.getOutputStream()));
                writer.write(json.toString());
                writer.close();

                InputStream in;
                int status = urlConnection.getResponseCode();

                if (status != HttpURLConnection.HTTP_OK)  {
                    in = urlConnection.getErrorStream();
                }
                else  {
                    in = urlConnection.getInputStream();
                }
                InputStreamReader inputStreamReader = new InputStreamReader(in);

                int inputStreamData = inputStreamReader.read();
                while (inputStreamData != -1) {
                    char current = (char) inputStreamData;
                    inputStreamData = inputStreamReader.read();
                    data += current;
                }
                Log.d("Debugg", "Response" + data);
                showToast("Point Cloud has been created");

            } catch (IOException e) {
                e.printStackTrace();
            } finally {
                if (urlConnection != null) {
                    urlConnection.disconnect();
                }
            }
        }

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

            String filefield = "image";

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
            outputStream.writeBytes("Content-Disposition: form-data; name=\"" + filefield + "\"; filename=\"" + q[idx] +"\"" + lineEnd);
            outputStream.writeBytes("Content-Type: image/jpeg" + lineEnd);
            outputStream.writeBytes("Content-Transfer-Encoding: binary" + lineEnd);
            outputStream.writeBytes(lineEnd);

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

                showToast("" + s);
                Log.d("Debugg", "Response" + response.toString());
            }else{
                showToast("Sending image Failed");

            }
        }



        @Override
        protected void onPostExecute(String s) {
            super.onPostExecute(s);

        }

    }

    protected void requestFile() {
        /**
         * When the user requests a file, send an Intent to the
         * server app.
         * files.
         */
        startActivityForResult(requestFileIntent, 0);
    }

    Void get_img(){
        String githubEndpoint = "http://" + loService.getText().toString() + ":5500/best";
        Log.d("Debugg", githubEndpoint);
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

    @SuppressLint("SetTextI18n")
    @Override
    public void onActivityResult(int requestCode, int resultCode,
                                 Intent returnIntent) {
        if (requestCode == SECOND_ACTIVITY_REQUEST_CODE) {
            if (resultCode == RESULT_OK) {

                // get String data from Intent
                String returnString = returnIntent.getStringExtra(Intent.EXTRA_TEXT);
                Log.d("Debugg", returnString);

                try {
                    JSONObject jsonObj = new JSONObject(returnString);
                    TextView all = (TextView) findViewById(R.id.textView7);
                    Log.d("Debugg", returnString);

                    all.setText("Deltax = "+jsonObj.getString("Delta-x")
                            + "\nDeltay = "+jsonObj.getString("Delta-y")
                            + "\nDeltaz = "+jsonObj.getString("Delta-z")
                            + "\nyaw = "+jsonObj.getString("yaw")
                            + "\npitch = "+jsonObj.getString("pitch")
                            + "\nroll = "+jsonObj.getString("roll"));
                } catch (JSONException e) {
                    e.printStackTrace();
                }

                get_img();



            }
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


                Log.d("File", filepath + "");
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
                // Get a regular file descriptor for the file
                FileDescriptor fd = inputPFD.getFileDescriptor();

                AsyncT asyncT = new AsyncT();
                asyncT.execute();
            }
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

