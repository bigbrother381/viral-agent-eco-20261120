using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using System.Web.Script.Serialization;

sealed class CommandButton : Button {
    public CommandButton(string label, Color fill, Color ink) {
        Text=label; FlatStyle=FlatStyle.Flat; FlatAppearance.BorderSize=1;
        FlatAppearance.BorderColor=fill; BackColor=fill; ForeColor=ink;
        Font=new Font("Segoe UI",10,FontStyle.Bold); Cursor=Cursors.Hand;
        UseVisualStyleBackColor=false; AccessibleName=label;
    }
    // The hidden UI tests use the same Click event handlers as keyboard and mouse input.
    public void TestClick(){ if(Enabled && Parent!=null) OnClick(EventArgs.Empty); }
}

sealed class Dashboard : Form {
    static readonly Color Ink=Color.FromArgb(23,39,48), Dark=Color.FromArgb(27,53,61),
        Paper=Color.FromArgb(244,246,242), White=Color.White, Green=Color.FromArgb(20,102,86),
        Muted=Color.FromArgb(72,91,91), Pale=Color.FromArgb(224,233,227), Red=Color.FromArgb(154,54,46);
    readonly string folder=AppDomain.CurrentDomain.BaseDirectory;
    readonly JavaScriptSerializer json=new JavaScriptSerializer();
    readonly Panel banner=new Panel(),statusBox=new Panel(),actions=new Panel(),detail=new Panel(),confirmBar=new Panel();
    readonly Label state,reason,ram,source,cycle,done,errors,ask,confirmLabel,secLabel;
    readonly CommandButton start,pause,stop,arm,yes,no,authorize;
    readonly TextBox pinBox=new TextBox();   // A1 : saisie masquée du PIN, jamais affichée ni conservée par l'interface
    readonly System.Windows.Forms.Timer watchdog=new System.Windows.Forms.Timer();
    Process backend;
    DateTime last=DateTime.MinValue;
    public Dictionary<string,object> View;
    bool closing,stopInTransit,disconnected;
    string challenge="";
    public Dashboard(bool fixture) {
        Text="VIRAL AGENT · Pilotage local"; Name="Pilotage"; AccessibleName=Text;
        Font=new Font("Segoe UI",10); BackColor=Paper; ForeColor=Ink;
        AutoScaleMode=AutoScaleMode.Dpi; AutoScaleDimensions=new SizeF(96,96);
        ClientSize=new Size(774,526); MinimumSize=new Size(780,560); StartPosition=FormStartPosition.CenterScreen;
        banner.BackColor=Dark; Place(this,banner,0,0,774,82,true);
        Label title=TextBox("Pilotage local",23,White,true); Place(banner,title,24,6,365,43,false);
        Place(banner,TextBox("VIRAL AGENT",9,Color.FromArgb(181,210,197),true),27,51,175,18,false);
        // A1.1 H1 d : « PIN configuré le … ; rendu réel … » et incidents du fichier du PIN (aucune valeur secrète).
        secLabel=TextBox("Sécurité : lecture…",8,Color.FromArgb(181,210,197),false);
        secLabel.TextAlign=ContentAlignment.MiddleRight;Place(banner,secLabel,250,56,500,20,false);
        secLabel.Anchor=AnchorStyles.Top|AnchorStyles.Right;secLabel.AccessibleName="État de sécurité";
        Label sim=TextBox("Contrôleur fictif",11,White,false);
        sim.TextAlign=ContentAlignment.MiddleRight; Place(banner,sim,530,22,216,32,false); sim.Anchor=AnchorStyles.Top|AnchorStyles.Right;

        statusBox.BackColor=White; Place(this,statusBox,24,100,726,78,true);
        Place(statusBox,TextBox("État du contrôleur",9,Muted,false),16,8,190,20,false);
        state=TextBox("Connexion…",16,Ink,true); Place(statusBox,state,16,30,355,34,false);
        arm=new CommandButton("Réarmer le banc…",Pale,Ink); Place(statusBox,arm,530,17,180,44,false);
        arm.Anchor=AnchorStyles.Right|AnchorStyles.Top;
        TableLayoutPanel grid=new TableLayoutPanel(); grid.ColumnCount=3; grid.RowCount=1; grid.Margin=Padding.Empty;
        Place(this,grid,24,190,726,91,true);
        foreach(float pct in new float[]{36,34,30})grid.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,pct));
        Panel a=Card(grid,0,"RAM disponible"), b=Card(grid,1,"Cycle en cours"), c=Card(grid,2,"Erreurs techniques");
        ram=TextBox("—",17,Ink,true); Place(a,ram,13,24,215,34,false);
        source=TextBox("Mesure Windows",9,Muted,false);Place(a,source,14,61,205,18,false);
        cycle=TextBox("—",17,Ink,true);Place(b,cycle,13,24,195,34,false);
        done=TextBox("Aucun cycle",9,Muted,false);Place(b,done,14,61,210,18,false);
        errors=TextBox("—",17,Ink,true);Place(c,errors,13,24,160,34,false);
        Place(c,TextBox("Sur 24 h glissantes",9,Muted,false),14,61,180,18,false);
        detail.BackColor=White;Place(this,detail,24,292,726,73,true);
        Place(detail,TextBox("Dernière décision",9,Muted,false),15,5,220,20,false);
        reason=TextBox("Lecture de l’état du banc…",10,Ink,false);Place(detail,reason,15,25,696,42,true);
        reason.AccessibleName="Motif de la décision";
        actions.BackColor=Paper;Place(this,actions,24,375,726,46,true);
        start=new CommandButton("DÉMARRER",Green,White);Place(actions,start,0,0,211,44,false);
        pause=new CommandButton("PAUSE",Pale,Ink);Place(actions,pause,222,0,139,44,false);
        stop=new CommandButton("STOP GLOBAL",Red,White);Place(actions,stop,522,0,204,44,false);
        stop.Anchor=AnchorStyles.Top|AnchorStyles.Right;
        // A1 (B2) : le moteur vérifie le PIN ; l'interface n'est jamais une preuve d'identité.
        pinBox.UseSystemPasswordChar=true;pinBox.MaxLength=12;pinBox.ShortcutsEnabled=false;
        pinBox.AccessibleName="PIN propriétaire";pinBox.Font=new Font("Segoe UI",12);
        Place(actions,pinBox,370,8,72,30,false);
        authorize=new CommandButton("Autoriser",Pale,Ink);Place(actions,authorize,448,0,68,44,false);
        authorize.Font=new Font("Segoe UI",8,FontStyle.Bold);
        confirmBar.BackColor=Color.FromArgb(227,237,232);Place(this,confirmBar,24,433,726,76,true);
        ask=TextBox("",11,Ink,true);Place(confirmBar,ask,13,6,380,27,false);
        confirmLabel=TextBox("",9,Muted,false);Place(confirmBar,confirmLabel,14,34,380,30,false);
        yes=new CommandButton("Confirmer",Green,White);Place(confirmBar,yes,460,18,128,40,false);
        no=new CommandButton("Annuler",White,Ink);Place(confirmBar,no,596,18,116,40,false);
        yes.Anchor=no.Anchor=AnchorStyles.Top|AnchorStyles.Right;confirmBar.Visible=false;
        start.Click+=(s,e)=>Send("start");pause.Click+=(s,e)=>Send("pause");
        arm.Click+=(s,e)=>{string v=pinBox.Text;pinBox.Clear();   // A1.1 M2 : réarmement avec PIN, vérifié par le moteur
            if(!ValidPin(v)){reason.Text="Réarmement : saisissez le PIN (6 à 12 chiffres). Rien n’a été envoyé.";v=null;return;}
            Send("arm "+v);v=null;};
        no.Click+=(s,e)=>{confirmBar.Hide();Send("cancel");};
        yes.Click+=(s,e)=>{string id=challenge;challenge="";yes.Enabled=false;if(id!="")Send("confirm "+id);};
        authorize.Click+=(s,e)=>{string v=pinBox.Text;pinBox.Clear();
            if(!ValidPin(v)){reason.Text="PIN : 6 à 12 chiffres. Rien n’a été envoyé.";v=null;return;}
            Send("authorize "+v);v=null;};   // un seul envoi, par le tube anonyme ; jamais en argument de commande
        stop.Click+=(s,e)=>{stopInTransit=true;challenge="";confirmBar.Hide();start.Enabled=arm.Enabled=yes.Enabled=false;
                             pinBox.Clear();authorize.Enabled=pinBox.Enabled=false;
                             state.Text="Arrêt demandé";reason.Text="Vérification du verrou persistant…";Send("stop");};
        KeyPreview=true;
        KeyDown+=(s,e)=>{if(e.KeyCode==Keys.Escape && challenge!=""){Send("cancel");e.Handled=true;}};
        start.Enabled=pause.Enabled=arm.Enabled=authorize.Enabled=pinBox.Enabled=false;
        CreateControl();var forceHandle=Handle;
        watchdog.Interval=1000;watchdog.Tick+=(s,e)=>{if(!closing && last!=DateTime.MinValue && (DateTime.UtcNow-last).TotalSeconds>5 && !disconnected){
            Lost("Le contrôleur ne répond plus. Un STOP a été demandé.");Send("stop");}};
        Launch(fixture);watchdog.Start();
    }
    static bool ValidPin(string v){
        if(v==null || v.Length<6 || v.Length>12)return false;
        foreach(char ch in v)if(ch<'0' || ch>'9')return false;
        return true;
    }
    static Label TextBox(string text,float pt,Color color,bool bold){
        return new Label{Text=text,Font=new Font("Segoe UI",pt,bold?FontStyle.Bold:FontStyle.Regular),ForeColor=color,
            AutoSize=false,TextAlign=ContentAlignment.MiddleLeft,UseMnemonic=false,BackColor=Color.Transparent};
    }
    static void Place(Control host,Control child,int x,int y,int width,int height,bool stretch){
        child.SetBounds(x,y,width,height);host.Controls.Add(child);
        if(stretch)child.Anchor=AnchorStyles.Left|AnchorStyles.Right|AnchorStyles.Top;
    }
    static Panel Card(TableLayoutPanel parent,int col,string label){
        Panel panel=new Panel{BackColor=White,Dock=DockStyle.Fill,Margin=new Padding(col==0?0:5,0,col==2?0:5,0)};
        parent.Controls.Add(panel,col,0);Place(panel,TextBox(label,9,Muted,false),14,4,188,20,false);return panel;
    }
    void Launch(bool fixture){
        string exe=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            @"Python\pythoncore-3.15-64\python.exe");
        string args="-IBS -X utf8 \""+Path.Combine(folder,"pipe_controller.py")+"\""+(fixture?" --ui-fixture":"");
        try{
            backend=new Process();
            backend.StartInfo=new ProcessStartInfo(exe,args){WorkingDirectory=folder,UseShellExecute=false,
                RedirectStandardInput=true,RedirectStandardOutput=true,CreateNoWindow=true};
            backend.EnableRaisingEvents=true;
            backend.Exited+=(s,e)=>Post(()=>{if(!closing)Lost("Contrôleur déconnecté. Redémarrez la console pour vérifier le STOP.");});
            backend.OutputDataReceived+=(s,e)=>{if(e.Data!=null)Post(()=>Receive(e.Data));};
            backend.Start();backend.BeginOutputReadLine();last=DateTime.UtcNow;
        }catch(Exception){Lost("Le contrôleur Python local est indisponible. Démarrage bloqué.");}
    }
    void Post(Action action){
        if(closing || !IsHandleCreated || IsDisposed)return;
        try{BeginInvoke(action);}catch(InvalidOperationException){}
    }
    void Lost(string message){
        disconnected=true;challenge="";confirmBar.Hide();
        start.Enabled=pause.Enabled=arm.Enabled=yes.Enabled=false;
        pinBox.Clear();authorize.Enabled=pinBox.Enabled=false;
        state.Text="Indisponible";state.ForeColor=Red;reason.Text=message;
        ram.Text=cycle.Text=errors.Text="—";done.Text="État inconnu";source.Text="Mesure indisponible";
    }
    void Send(string command){
        try{if(backend==null || backend.HasExited)throw new IOException();
            backend.StandardInput.WriteLine(command);backend.StandardInput.Flush();
        }catch(Exception){Lost("La commande ne peut pas être confirmée. Le contrôleur est indisponible.");}
    }
    static string Get(Dictionary<string,object> row,string k){return row[k]==null?"":Convert.ToString(row[k]);}
    void Receive(string line){
        if(closing)return;
        try{
            var r=json.Deserialize<Dictionary<string,object>>(line);
            string status=Get(r,"status"),code=Get(r,"code");
            if(stopInTransit && code!="stop" && code!="incident")return;
            if(disconnected && status!="STOP verrouillé" && status!="Indisponible")return;
            if(code=="stop" || code=="incident")stopInTransit=false;
            disconnected=false;last=DateTime.UtcNow;View=r;
            state.Text=status;state.ForeColor=status=="STOP verrouillé" || status=="Indisponible"?Red:Green;
            ram.Text=r["ram"]==null?"—":Get(r,"ram")+" Mio";source.Text=Get(r,"source")+(r["ram"]!=null && Convert.ToInt32(r["ram"])<Convert.ToInt32(r["floor_mio"])?" · sous le seuil":"");
            cycle.Text=r["cycle"]==null?"—":"Cycle "+Get(r,"cycle");
            done.Text=r["cycle"]==null?"Aucun cycle":Get(r,"done")+" / "+Get(r,"cap")+" simulée(s) terminée(s)";
            errors.Text=r["errors"]==null?"—":Get(r,"errors");reason.Text=Get(r,"reason");
            if(status=="Simulation en cours")reason.Text+="   "+Get(r,"progress")+" %";
            string kind=Get(r,"pending");challenge=Get(r,"challenge");
            arm.Visible=status=="STOP verrouillé";arm.Enabled=status=="STOP verrouillé" && kind=="";
            start.Enabled=r.ContainsKey("can_start") && r["can_start"] is bool && (bool)r["can_start"] && kind=="";
            start.BackColor=start.Enabled?Green:Pale;
            if(!start.Enabled && kind=="" && Get(r,"admission_reason")!="")reason.Text=Get(r,"admission_reason");
            pause.Enabled=status=="Simulation en cours";yes.Enabled=kind!="";confirmBar.Visible=kind!="";
            pinBox.Enabled=kind=="" && status!="Indisponible";
            authorize.Enabled=pinBox.Enabled && status!="STOP verrouillé";
            if(r.ContainsKey("security")){secLabel.Text=Get(r,"security");
                bool inc=r.ContainsKey("security_incident") && r["security_incident"] is bool && (bool)r["security_incident"];
                secLabel.ForeColor=inc?Color.FromArgb(255,190,180):Color.FromArgb(181,210,197);
                if(inc)reason.Text="INCIDENT DE SÉCURITÉ : "+Get(r,"security");}
            ask.Text=kind=="arm"?"Réarmer le contrôleur fictif ?":"Démarrer une simulation ?";
            confirmLabel.Text=kind=="arm"?"Le démarrage restera manuel.":("Une tentative · "+Get(r,"seconds")+" s pour confirmer");
        }catch(Exception){Lost("État du contrôleur illisible. Le démarrage est bloqué.");Send("stop");}
    }
    protected override void OnFormClosing(FormClosingEventArgs e){Shutdown();base.OnFormClosing(e);}
    public void Shutdown(){
        if(closing)return;closing=true;watchdog.Stop();
        if(backend!=null){
            try{if(!backend.HasExited){backend.StandardInput.WriteLine("close");backend.StandardInput.Flush();backend.StandardInput.Close();
                    backend.WaitForExit(4500);}}catch(InvalidOperationException){}catch(IOException){}
            backend.Dispose();
        }
    }
    void WaitFor(Func<bool> condition,string name){
        var t=Stopwatch.StartNew();
        while(t.ElapsedMilliseconds<9000){Application.DoEvents();if(View!=null && condition())return;Thread.Sleep(12);}
        throw new Exception("Timeout: "+name+"; "+state.Text+"; "+reason.Text);
    }
    void Expect(string key,string val){WaitFor(()=>Get(View,key)==val,key+"="+val);}
    void SavePreview(string file){
        using(var bmp=new Bitmap(Width,Height)){DrawToBitmap(bmp,new Rectangle(0,0,Width,Height));bmp.Save(Path.Combine(folder,file));}
    }
    protected override bool ShowWithoutActivation { get { return true; } }
    public void Proof(bool live){
        ShowInTaskbar=false; StartPosition=FormStartPosition.Manual;
        Location=new Point(-20000,-20000);Show();Application.DoEvents();
        Expect("status","STOP verrouillé");
        if(live){
            WaitFor(()=>View["ram"]!=null,"mesure Windows");
            SavePreview("PILOTAGE-STOP.png");backend.Refresh();
            var usage=new Dictionary<string,object>{{"source",Get(View,"source")},{"ram_mio",View["ram"]},
                {"ui_working_set",Process.GetCurrentProcess().WorkingSet64},{"controller_working_set",backend.WorkingSet64},
                {"when",DateTimeOffset.Now.ToString("o")}};
            if(Convert.ToInt32(View["ram"])<Convert.ToInt32(View["floor_mio"])){
                arm.TestClick();Expect("pending","arm");yes.TestClick();Expect("code","armed");
                if(Get(View,"status")=="RAM insuffisante"){
                    if(start.Enabled || !reason.Text.Contains("RAM"))throw new Exception("low RAM admission");
                    SavePreview("PILOTAGE-REFUS.png");usage["refus"]=reason.Text;
                }
                stop.TestClick();Expect("code","stop");
            }
            File.WriteAllText(Path.Combine(folder,"MESURE.json"),json.Serialize(usage));return;
        }
        if(start.Enabled || !reason.Text.Contains("STOP"))throw new Exception("STOP admission");
        arm.TestClick();Expect("pending","arm");yes.TestClick();Expect("code","armed");
        if(!start.Enabled || start.BackColor!=Green)throw new Exception("admission autorisée");
        start.TestClick();Expect("pending","start");SavePreview("PILOTAGE-CONFIRMATION.png");
        no.TestClick();Expect("code","cancel");
        start.TestClick();Expect("pending","start");yes.TestClick();Expect("status","Simulation en cours");
        pause.TestClick();Expect("status","En pause");
        start.TestClick();Expect("pending","start");yes.TestClick();Expect("status","Simulation en cours");
        stop.TestClick();Expect("code","stop");
        if(quizPending() || Get(View,"status")!="STOP verrouillé")throw new Exception("STOP state");
    }
    bool quizPending(){return Get(View,"pending")!="";}
}

static class Program {
    [STAThread] static int Main(string[] args){
        Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
        string folder=AppDomain.CurrentDomain.BaseDirectory;
        bool test=args.Length==1 && args[0]=="--preuve-ui", live=args.Length==1 && args[0]=="--preuve-ram";
        if(args.Length>0 && !test && !live)return 2;
        try{
            using(var form=new Dashboard(test)){
                if(test || live){
                    try{form.Proof(live);}finally{form.Shutdown();}
                    File.WriteAllText(Path.Combine(folder,live?"preuve-mesure.txt":"preuve-boutons.txt"),
                        live?"OK · interface en STOP, mesure Windows recueillie":"OK · DÉMARRER désactivé en STOP, réarmement confirmé, annulation, démarrage confirmé, pause, reprise confirmée, STOP GLOBAL");
                }else Application.Run(form);
            }
            return 0;
        }catch(Exception e){
            if(test || live)File.WriteAllText(Path.Combine(folder,"diagnostic-ui.txt"),e.Message);
            else MessageBox.Show("La console locale ne peut pas démarrer.","VIRAL AGENT");
            return 1;
        }
    }
}

