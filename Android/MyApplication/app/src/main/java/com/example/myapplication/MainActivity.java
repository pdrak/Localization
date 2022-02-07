package com.example.myapplication;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.AsyncTask;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.provider.MediaStore;
import android.util.Log;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;
import androidx.constraintlayout.core.motion.utils.Utils;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.DataOutputStream;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.Writer;
import java.net.HttpURLConnection;
import java.net.MalformedURLException;
import java.net.URL;


public class MainActivity extends AppCompatActivity {

    Button buttonSendJSON,buttonOpenCamera;
    EditText deService,loService,imageServer;
    String deURL,isURLString,filepath;
    private Intent requestFileIntent;
    private ParcelFileDescriptor inputPFD;
    JSONObject json = new JSONObject();
    JSONObject source = new JSONObject();
    JSONObject inputs = new JSONObject();
    JSONObject outputs = new JSONObject();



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
        imageServer = (EditText)findViewById(R.id.isURL);

        buttonSendJSON.setOnClickListener(handler);
        buttonOpenCamera.setOnClickListener(handler);


    }

    View.OnClickListener handler = new View.OnClickListener(){

        public void onClick(View v) {

            if(v==buttonOpenCamera){
                // doStuff
                Intent intentMain = new Intent(MainActivity.this ,
                        CameraActivity.class);
                Log.d("Layout "," Switch ");
                MainActivity.this.startActivity(intentMain);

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
        //isURLString = imageServer.getText().toString();
        isURLString = "195.251.117.246:5000";
        source.put("projectId", "BZsQU9BLBbC3SmdagFIV");
        source.put("sceneId", "ehqzFq5j7did6oNlyQyt");
        inputs.put("color","http://" + isURLString + "/" + filenameString[idx]);
        outputs.put("pcloud", "http://" + isURLString + "/save/u2215point_cloud.ply" );
        outputs.put("mesh", "http://" + isURLString + "/save/mesh.obj");
        outputs.put("depth", "http:/" + isURLString + "/save/depth.png");
        outputs.put("depth_exr", "http://" + isURLString + "/save/depth_map_exr.exr");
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
                URL url = new URL("http://195.251.117.246:8080/predictions/unet");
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

            URL url = new URL("http://195.251.117.246:5500/");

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

            FileInputStream fileInputStream = new FileInputStream(inputPFD.getFileDescriptor());

            bytesAvailable = fileInputStream.available();
            bufferSize = Math.min(bytesAvailable, maxBufferSize);
            buffer = new byte[bufferSize];

            bytesRead = fileInputStream.read(buffer, 0, bufferSize);
            while(bytesRead > 0) {
                outputStream.write(buffer, 0, bufferSize);
                bytesAvailable = fileInputStream.available();
                bufferSize = Math.min(bytesAvailable, maxBufferSize);
                bytesRead = fileInputStream.read(buffer, 0, bufferSize);
            }

            outputStream.writeBytes(lineEnd);
            outputStream.writeBytes(twoHyphens + boundary + twoHyphens + lineEnd);

            inputStream = connection.getInputStream();

            int status = connection.getResponseCode();
            if (status == HttpURLConnection.HTTP_OK) {
                BufferedReader in = new BufferedReader(new InputStreamReader(connection.getInputStream()));
                StringBuffer response = new StringBuffer();
                String inputLine;


                while ((inputLine = in.readLine()) != null) {
                    response.append(inputLine);
                }

                inputStream.close();
                connection.disconnect();
                fileInputStream.close();
                outputStream.flush();
                outputStream.close();

                showToast("Is Sent");
                Log.d("Debugg", "Response" + response.toString());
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

    @Override
    public void onActivityResult(int requestCode, int resultCode,
                                 Intent returnIntent) {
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
            filepath = getRealPathFromURI(this,returnUri);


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

