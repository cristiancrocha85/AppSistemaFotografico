package com.sistemafotografico.lembretes;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * Lembretes dos trabalhos (notificações), agendados no AlarmManager do Android.
 *
 * O Python (nucleo/notificacoes.py) chama agendar(contexto, json) com a lista calculada em
 * nucleo/lembretes.py: [{chave, quando "aaaa-mm-ddThh:mm", titulo, texto}].
 * A lista fica guardada aqui (SharedPreferences) para:
 *  - mostrar o aviso na hora (o alarme só leva a chave; o texto vem da lista guardada);
 *  - agendar tudo de novo quando o celular reinicia, o app é atualizado ou o relógio muda.
 */
public class Lembretes extends BroadcastReceiver {

    static final String PREFS = "lembretes_sistema_fotografico";
    static final String CANAL = "lembretes_trabalhos";
    static final String ACAO = "com.sistemafotografico.lembretes.DISPARAR";

    // ------------------------------------------------------------------ chamado pelo Python
    public static int agendar(Context ctx, String json) {
        SharedPreferences prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        prefs.edit().putString("lista", json == null ? "[]" : json).apply();
        return reagendar(ctx);
    }

    /** O usuário pode ter bloqueado as notificações do app nas configurações do Android. */
    public static boolean permitido(Context ctx) {
        NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
        return nm == null || nm.areNotificationsEnabled();
    }

    /** Mostra um aviso de teste agora. */
    public static void testar(Context ctx) {
        mostrar(ctx, 7, "Teste de notificação", "Os lembretes dos trabalhos vão aparecer assim.");
    }

    // ------------------------------------------------------------------ Android
    @Override
    public void onReceive(Context ctx, Intent intent) {
        String acao = intent == null ? null : intent.getAction();
        if (ACAO.equals(acao)) {
            String chave = intent.getStringExtra("chave");
            JSONObject item = procurar(ctx, chave);
            if (item != null) {
                mostrar(ctx, codigo(chave), item.optString("titulo", "Lembrete"), item.optString("texto", ""));
            }
        } else {
            // celular reiniciou, app atualizado, hora ou fuso mudou: os alarmes somem, agenda de novo
            reagendar(ctx);
        }
    }

    // ------------------------------------------------------------------ interno
    static int codigo(String chave) {
        return chave == null ? 0 : (chave.hashCode() & 0x7fffffff);
    }

    static JSONArray lista(Context ctx) {
        try {
            return new JSONArray(ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getString("lista", "[]"));
        } catch (Exception e) {
            return new JSONArray();
        }
    }

    static JSONObject procurar(Context ctx, String chave) {
        if (chave == null) return null;
        JSONArray l = lista(ctx);
        for (int i = 0; i < l.length(); i++) {
            JSONObject o = l.optJSONObject(i);
            if (o != null && chave.equals(o.optString("chave"))) return o;
        }
        return null;
    }

    static PendingIntent intencao(Context ctx, String chave, int flagsExtra) {
        Intent i = new Intent(ctx, Lembretes.class);
        i.setAction(ACAO);
        i.putExtra("chave", chave);
        int flags = flagsExtra;
        if (Build.VERSION.SDK_INT >= 23) flags |= PendingIntent.FLAG_IMMUTABLE;
        return PendingIntent.getBroadcast(ctx, codigo(chave), i, flags);
    }

    static synchronized int reagendar(Context ctx) {
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return 0;
        SharedPreferences prefs = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);

        // cancela os que foram agendados da última vez
        String antigos = prefs.getString("agendados", "");
        if (!antigos.isEmpty()) {
            for (String chave : antigos.split("\n")) {
                if (chave.isEmpty()) continue;
                PendingIntent pi = intencao(ctx, chave, PendingIntent.FLAG_NO_CREATE);
                if (pi != null) {
                    am.cancel(pi);
                    pi.cancel();
                }
            }
        }

        SimpleDateFormat formato = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm", Locale.US);  // fuso do celular
        long agora = System.currentTimeMillis();
        boolean exato = Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms();
        JSONArray l = lista(ctx);
        StringBuilder agendados = new StringBuilder();
        int total = 0;
        for (int i = 0; i < l.length(); i++) {
            JSONObject o = l.optJSONObject(i);
            if (o == null) continue;
            String chave = o.optString("chave", "");
            long quando;
            try {
                Date d = formato.parse(o.optString("quando", ""));
                if (d == null) continue;
                quando = d.getTime();
            } catch (Exception e) {
                continue;
            }
            if (chave.isEmpty() || quando <= agora) continue;
            PendingIntent pi = intencao(ctx, chave, PendingIntent.FLAG_UPDATE_CURRENT);
            try {
                if (exato) {
                    am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quando, pi);
                } else {
                    am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quando, pi);
                }
            } catch (SecurityException e) {
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, quando, pi);
            }
            agendados.append(chave).append('\n');
            total++;
        }
        prefs.edit().putString("agendados", agendados.toString()).apply();
        return total;
    }

    static void criarCanal(Context ctx, NotificationManager nm) {
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CANAL) == null) {
            NotificationChannel canal = new NotificationChannel(CANAL, "Lembretes dos trabalhos",
                    NotificationManager.IMPORTANCE_HIGH);
            canal.setDescription("Avisos antes dos trabalhos marcados na agenda");
            nm.createNotificationChannel(canal);
        }
    }

    static void mostrar(Context ctx, int id, String titulo, String texto) {
        NotificationManager nm = (NotificationManager) ctx.getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm == null) return;
        criarCanal(ctx, nm);

        // tocar no aviso abre o app
        PendingIntent abrir = null;
        Intent inicio = ctx.getPackageManager().getLaunchIntentForPackage(ctx.getPackageName());
        if (inicio != null) {
            inicio.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            int flags = PendingIntent.FLAG_UPDATE_CURRENT;
            if (Build.VERSION.SDK_INT >= 23) flags |= PendingIntent.FLAG_IMMUTABLE;
            abrir = PendingIntent.getActivity(ctx, id, inicio, flags);
        }

        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(ctx, CANAL)
                : new Notification.Builder(ctx);
        b.setSmallIcon(android.R.drawable.ic_popup_reminder)
                .setContentTitle(titulo)
                .setContentText(texto)
                .setStyle(new Notification.BigTextStyle().bigText(texto))
                .setAutoCancel(true)
                .setWhen(System.currentTimeMillis())
                .setShowWhen(true)
                .setCategory(Notification.CATEGORY_EVENT);
        if (Build.VERSION.SDK_INT < 26) {
            b.setPriority(Notification.PRIORITY_HIGH).setDefaults(Notification.DEFAULT_ALL);
        }
        if (abrir != null) b.setContentIntent(abrir);
        try {
            nm.notify(id, b.build());
        } catch (SecurityException e) {
            // Android 13+: sem a permissão de notificações o aviso não aparece
        }
    }
}
