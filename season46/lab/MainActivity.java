package course.lake46;

import android.app.Activity;
import android.app.ActivityManager;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.*;
import org.pytorch.executorch.EValue;
import org.pytorch.executorch.Module;
import org.pytorch.executorch.Tensor;

/** Classroom protocol. Only preset questions. No network or user identifiers. */
public final class MainActivity extends Activity {
    private final ExecutorService queue=Executors.newSingleThreadExecutor();
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final long created=now();
    private long epoch, start;
    private int count;
    private boolean busy, active, ready, loop;
    private JSONObject spec;
    private JSONArray cases;
    private TextView view;
    private Spinner select;
    private Button one, run;
    private Module model;
    private File modelFile;
    private String stamp;
    private static long now(){return SystemClock.elapsedRealtimeNanos();}
    private static double ms(long ns){return ns/1e6;}
    private void display(String s){view.setText("湖畔夜跑 · 公告版 1\n"+s);}
    private static byte[] read(InputStream source) throws IOException {
        try(InputStream in=source; ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] b=new byte[8192];
            for(int n;(n=in.read(b))!=-1;)out.write(b,0,n);
            return out.toByteArray();
        }
    }
    @Override protected void onCreate(Bundle state){
        super.onCreate(state);
        LinearLayout col=new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(32,64,32,32);
        select=new Spinner(this);
        one=new Button(this); one.setText("查公告");
        run=new Button(this); run.setText("十分钟测试 / 停止");
        view=new TextView(this); view.setTextSize(20);
        col.addView(select); col.addView(one); col.addView(run); col.addView(view);
        ScrollView scroll=new ScrollView(this); scroll.addView(col); setContentView(scroll);
        display("加载中"); one.setEnabled(false); run.setEnabled(false);
        one.setOnClickListener(v->{ if(!loop && !busy)ask(select.getSelectedItemPosition()); });
        run.setOnClickListener(v->{
            if(loop){stopRun("已停止");return;}
            if(!ready || busy)return;
            loop=true; count=0; start=now();
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            ask(0);
        });
        queue.execute(()->{
            try{
                spec=new JSONObject(new String(read(getAssets().open("card.json")),"UTF-8"));
                cases=spec.getJSONArray("cases");
                stamp=spec.getString("sha256");
                String[] list=new String[cases.length()];
                for(int i=0;i<list.length;i++) list[i]=cases.getJSONArray(i).getString(0);
                byte[] bytes=read(getAssets().open("lake.pte"));
                StringBuilder hash=new StringBuilder();
                for(byte b:MessageDigest.getInstance("SHA-256").digest(bytes))
                    hash.append(String.format("%02x",b&255));
                if(!stamp.equals(hash.toString()))throw new IOException("wrong model");
                modelFile=new File(getFilesDir(),"model-"+created+".pte");
                try(FileOutputStream out=new FileOutputStream(modelFile)){out.write(bytes);}
                model=Module.load(modelFile.getAbsolutePath());
                long loaded=now();
                runOnUiThread(()->{
                    if(isDestroyed())return;
                    select.setAdapter(new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,list));
                    if(state!=null && stamp.equals(state.getString("stamp"))){
                        int prev=state.getInt("item",0);
                        if(prev>=0 && prev<list.length)select.setSelection(prev);
                    }
                    display("可提问，准备耗时 "+Math.round(ms(loaded-created))+" ms");
                    ready=true; one.setEnabled(true); run.setEnabled(true);
                });
            }catch(Exception|LinkageError e){fail(e);}
        });
    }
    private void fail(Throwable e){
        runOnUiThread(()->{
            if(isDestroyed())return;
            stopRun("失败，请检查模型和运行库 "+e.getClass().getSimpleName());
            ready=false; one.setEnabled(false); run.setEnabled(false);
        });
    }
    private void stopRun(String reason){
        loop=false; epoch++; busy=false; ui.removeCallbacksAndMessages(null);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        display(reason);
    }
    private void ask(int i){
        if(!active || !ready || busy)return;
        if(loop && now()-start>=600_000_000_000L){stopRun("十分钟结束");return;}
        busy=true;
        final long ticket=++epoch, submitted=now();
        final int seq=loop?count:-1;
        final long group=loop?start:submitted;
        select.setSelection(i);
        queue.execute(()->{
            try{
                ActivityManager.MemoryInfo mem=new ActivityManager.MemoryInfo();
                getSystemService(ActivityManager.class).getMemoryInfo(mem);
                int heat=getSystemService(PowerManager.class).getCurrentThermalStatus();
                if(mem.lowMemory || heat>=PowerManager.THERMAL_STATUS_SEVERE){
                    runOnUiThread(()->{if(ticket==epoch)stopRun("内存紧张或热状态严重，已暂停");});
                    return;
                }
                JSONArray pair=cases.getJSONArray(i);
                String q=pair.getString(0);
                float[] x=new float[12];
                for(int j=0;j<x.length;j++) if(q.equals(spec.getJSONArray("words").getString(j)))x[j]=1f;
                Tensor t=Tensor.fromBlob(x,new long[]{1,12});
                long before=now();
                Tensor out=model.forward(EValue.from(t))[0].toTensor();
                float[] scores=out.getDataAsFloatArray();
                long after=now();
                if(!Arrays.equals(out.shape(),new long[]{1,4}) || scores.length!=4)
                    throw new IllegalArgumentException("shape");
                int k=-1,num=0;
                for(int j=0;j<4;j++){
                    if(!Float.isFinite(scores[j]))throw new IllegalArgumentException("score");
                    if(scores[j]>=.5f){k=j;num++;}
                }
                String value=(num==1)?spec.getJSONObject("event")
                    .getString(spec.getJSONArray("keys").getString(k)):null;
                boolean ok=value==null?pair.isNull(1):value.equals(pair.getString(1));
                JSONObject row=new JSONObject().put("group",group).put("n",seq).put("case",i)
                    .put("model",Build.MODEL).put("sdk",Build.VERSION.SDK_INT).put("sha256",stamp)
                    .put("at_ms",ms(submitted-group)).put("forward_ms",ms(after-before))
                    .put("thermal",heat).put("ok",ok).put("answered",value!=null);
                runOnUiThread(()->{
                    if(epoch!=ticket || !active)return;
                    display(q+"\n"+(value==null?"待现场确认":value)+"\n"+(ok?"符合题单":"与题单不符"));
                    view.getViewTreeObserver().addOnPreDrawListener(new ViewTreeObserver.OnPreDrawListener(){
                        @Override public boolean onPreDraw(){
                            view.getViewTreeObserver().removeOnPreDrawListener(this);
                            if(epoch!=ticket || !active)return true;
                            long frame=now();
                            queue.execute(()->append(row,ms(frame-submitted),ticket));
                            return true;
                        }
                    });
                    view.invalidate();
                });
            }catch(Exception|LinkageError e){fail(e);}
        });
    }
    private void append(JSONObject row,double elapsed,long ticket){
        try{
            row.put("predraw_ms",elapsed).put("pss_kb",Debug.getPss());
            Intent b=registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if(b!=null && b.hasExtra(BatteryManager.EXTRA_TEMPERATURE))
                row.put("battery_raw",b.getIntExtra(BatteryManager.EXTRA_TEMPERATURE,0));
            try(FileOutputStream out=openFileOutput("runs.jsonl",MODE_APPEND)){
                out.write((row.toString()+"\n").getBytes("UTF-8"));
            }
            runOnUiThread(()->{
                if(epoch!=ticket)return;
                busy=false;
                if(loop && active){
                    count++;
                    ui.postDelayed(()->{if(loop && ticket==epoch)ask(count%cases.length());},1000);
                }
            });
        }catch(Exception e){fail(e);}
    }
    @Override protected void onSaveInstanceState(Bundle out){
        super.onSaveInstanceState(out);
        if(ready){out.putString("stamp",stamp);out.putInt("item",select.getSelectedItemPosition());}
    }
    @Override protected void onStart(){super.onStart();active=true;}
    @Override protected void onStop(){
        active=false;
        if(loop || busy)stopRun("已暂停，回到前台可重新查询");
        super.onStop();
    }
    @Override protected void onDestroy(){
        epoch++; ui.removeCallbacksAndMessages(null);
        queue.execute(()->{
            if(model!=null)model.destroy();
            if(modelFile!=null)modelFile.delete();
        });
        queue.shutdown();
        super.onDestroy();
    }
}
