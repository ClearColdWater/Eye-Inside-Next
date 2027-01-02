package io.github.mjtb49.strongholdtrainer.map;

import com.google.gson.JsonPrimitive;
import io.github.mjtb49.strongholdtrainer.util.OptionTracker;
import net.fabricmc.api.ClientModInitializer;
import net.minecraft.client.MinecraftClient;
import net.minecraft.client.gui.screen.TitleScreen;
import net.minecraft.client.gui.screen.world.CreateWorldScreen;
import net.minecraft.client.util.ScreenshotUtils;
import net.minecraft.entity.effect.StatusEffectInstance;
import net.minecraft.entity.effect.StatusEffects;
import net.minecraft.resource.DataPackSettings;
import net.minecraft.world.Difficulty;
import net.minecraft.world.GameMode;
import net.minecraft.world.GameRules;
import net.minecraft.world.gen.GeneratorOptions;
import net.minecraft.world.level.LevelInfo;
import org.lwjgl.glfw.GLFW;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

/** Developer-only client entry point for a separate, disposable single-player world. */
public final class SightLab implements ClientModInitializer {
    private MinecraftClient mc;
    private Path dir;
    private List<String> views;
    private int index;
    private SightDeck deck;
    private boolean first = true;
    private boolean repeat;
    private static final int BATCH = 16;

    @Override public void onInitializeClient() {
        var thread = new Thread(() -> {
            try { run(); } catch (Exception e) { e.printStackTrace(); }
        }, "Sight lab");
        thread.setDaemon(true);
        thread.start();
    }

    private void on(Runnable task) { mc.submit(task).join(); }

    private void run() throws Exception {
        Thread.sleep(2500);
        mc = MinecraftClient.getInstance();
        dir = mc.runDirectory.getCanonicalFile().toPath();
        if (!dir.endsWith(Path.of("build","sight-tuner","game"))) throw new IllegalStateException("Wrong game directory");
        Path list = Path.of(System.getProperty("lab.views"));
        repeat = list.getFileName().toString().equals("repeat.txt");
        views = Files.readAllLines(list);
        Path labels = dir.resolve("config/stronghold-trainer/sight-labels.jsonl");
        index = Integer.parseInt(System.getProperty("lab.start", "1")) - 1;
        if (repeat && index == -1) index = SightDeck.resumeIndex(views, labels);
        if (index < 0 || index >= views.size()) throw new IllegalArgumentException("Invalid starting scene");
        for (int i=0;i<240 && (!(mc.currentScreen instanceof TitleScreen) || mc.getOverlay()!=null);i++)
            Thread.sleep(500);
        on(() -> {
            if (!(mc.currentScreen instanceof TitleScreen)) throw new IllegalStateException("Missing title screen");
            mc.options.pauseOnLostFocus=false;
            mc.options.guiScale=2;
            mc.options.viewDistance=6;
            mc.options.gamma=1;
            mc.options.hudHidden=false;
            mc.options.bobView=false;
            mc.options.fov=90;
            mc.onResolutionChanged();
            OptionTracker.setOption(OptionTracker.Option.HINTS,new JsonPrimitive(true));
            OptionTracker.setOption(OptionTracker.Option.TRACE,new JsonPrimitive(false));
            OptionTracker.setOption(OptionTracker.Option.PREDICTED,new JsonPrimitive(false));
            OptionTracker.setOption(OptionTracker.Option.GROUND_TRUTH,new JsonPrimitive(false));
            var c=new CreateWorldScreen(mc.currentScreen);
            mc.openScreen(c);
            var opt=c.moreOptionsDialog.getGeneratorOptions(false);
            String name="SightLab-"+System.nanoTime();
            var info=new LevelInfo(name, GameMode.CREATIVE, false, Difficulty.PEACEFUL, true,
                    new GameRules(), DataPackSettings.SAFE_MODE);
            mc.method_29607(name,info,c.moreOptionsDialog.method_29700(),new GeneratorOptions(352L,true,false,opt.getDimensionMap()));
        });
        for(int i=0;i<360 && (mc.player==null || mc.currentScreen!=null);i++) Thread.sleep(450);
        Thread.sleep(2200);
        if(mc.player==null) throw new IllegalStateException("No player");
        var owner=mc.getServer();
        if (repeat) {
            on(() -> {
                if (!SightTuner.active()) SightTuner.toggle();
                if (!SightTuner.masked()) SightTuner.toggleBlind();
            });
        } else if (views.get(0).split(" +").length == 9) {
            on(() -> { if (!SightTuner.active()) SightTuner.toggle(); });
            deck = new SightDeck(views,SightTuner.settings,labels);
        }
        jump();
        int previous=0;
        while (mc.isRunning() && mc.player!=null && mc.getServer()==owner) {
            Thread.sleep(20);
            int key=mc.submit(() -> {
                if(!mc.isWindowFocused() || (mc.currentScreen!=null && !(mc.currentScreen instanceof SightScreen))) return 0;
                long window=mc.getWindow().getHandle();
                if(GLFW.glfwGetKey(window,GLFW.GLFW_KEY_PAGE_UP)==GLFW.GLFW_PRESS) return -1;
                if(GLFW.glfwGetKey(window,GLFW.GLFW_KEY_PAGE_DOWN)==GLFW.GLFW_PRESS) return 1;
                if(GLFW.glfwGetKey(window,GLFW.GLFW_KEY_HOME)==GLFW.GLFW_PRESS) return 2;
                return 0;
            }).join();
            if (key!=0 && previous==0) {
                if (deck != null) deck.readAnswers();
                if (key==2) on(() -> mc.worldRenderer.reload());
                else if (repeat) {
                    int next = index + key;
                    if (next < 0 || next >= views.size()) {
                        String msg = next < 0 ? "已到补测首题" : "已到补测末题，PgUp 可回看";
                        on(() -> mc.player.sendMessage(new net.minecraft.text.LiteralText(msg),false));
                        previous=key;
                        continue;
                    }
                    index=next;
                }
                else if (deck==null) index=Math.floorMod(index+key,views.size());
                else if (key<0) deck.previous();
                else deck.next();
                jump();
            }
            previous=key;
        }
    }

    private void jump() throws Exception {
        String[] fields=deck == null ? views.get(index).split(" +") : deck.current().fields();
        String id=fields[0];
        double x=Double.parseDouble(fields[1]), y=Double.parseDouble(fields[2]), z=Double.parseDouble(fields[3]);
        float yaw=Float.parseFloat(fields[4]), pitch=Float.parseFloat(fields[5]);
        boolean panel=first || mc.currentScreen instanceof SightScreen;
        if (panel) on(()->{ if(mc.currentScreen instanceof SightScreen) mc.currentScreen.onClose(); });
        var server=mc.getServer();
        server.submit(()->{
            var player=server.getPlayerManager().getPlayerList().get(0);
            if(!player.isSpectator()) player.setGameMode(GameMode.SPECTATOR);
            player.addStatusEffect(new StatusEffectInstance(StatusEffects.NIGHT_VISION,200000,0,false,false,false));
            player.setVelocity(0,0,0);
            player.teleport(player.getServerWorld(),x,y-1.62,z,yaw,pitch);
            player.setHeadYaw(yaw);
        }).join();
        Thread.sleep(350);
        for(int i=0;i<140 && (mc.player==null || mc.currentScreen!=null || mc.player.squaredDistanceTo(x,y-1.62,z)>1);i++)
            Thread.sleep(100);
        Thread.sleep(first ? 2300 : 1500);
        on(() -> mc.worldRenderer.scheduleTerrainUpdate());
        for (int i=0; i<12 && !mc.submit(() -> mc.worldRenderer.isTerrainRenderComplete()).join(); i++)
            Thread.sleep(100);
        // On a long teleport the camera can arrive before the chunk containing the door.
        var gate = fields.length > 7 ? SightDeck.Trial.observation(SightSettings.Gate.valueOf(fields[7]))
                : SightSettings.Gate.EXIT;
        if (first) on(() -> { if (!SightTuner.active()) SightTuner.toggle(); });
        for (int i=0; i<12; i++) {
            if (mc.submit(() -> !SightTuner.active() || mc.currentScreen != null
                    || SightTuner.selectScene(id,fields[6],gate)).join()) break;
            Thread.sleep(150);
        }
        on(()->{
            if(mc.player==null || mc.currentScreen!=null || mc.getServer()!=server) return;
            mc.player.yaw=yaw;
            mc.player.pitch=pitch;
            mc.getToastManager().clear();
            String tip = deck == null ? (index+1)+"/"+views.size()+"  "+id+"    PgUp / PgDn 切换场景    Home 复位"
                    : deck.progress()+"    PgDn 继续或跳组    PgUp 返回    Home 复位";
            if (repeat) {
                tip = "补测 "+(index+1)+"/"+views.size()+"   第 "+(1+index/BATCH)+" 批  "+(1+index%BATCH)+"/"+BATCH
                        +"   "+id+"    PgUp / PgDn 切题    Home 复位";
            }
            if (SightTuner.active()) {
                if (!SightTuner.selectScene(id, fields[6], gate)) {
                    tip += "    预设目标未列出，请检查区块或上游门槛";
                }
                if (panel) SightTuner.open();
            }
            mc.inGameHud.getChatHud().clear(false);
            mc.player.sendMessage(new net.minecraft.text.LiteralText(tip),false);
            System.out.println("SIGHT LAB READY "+id+" "+mc.gameRenderer.getCamera().getPos()+" "+SightTuner.target());
        });
        if(first && Boolean.getBoolean("lab.verifyView")) {
            Thread.sleep(800);
            on(()->{
                try(var img=ScreenshotUtils.takeScreenshot(mc.getWindow().getFramebufferWidth(),mc.getWindow().getFramebufferHeight(),mc.getFramebuffer())){
                    String name = repeat ? "opening-repeat.png" :
                            System.getProperty("lab.views").endsWith("balanced.txt") ? "opening-balanced.png" : "opening.png";
                    img.writeFile(dir.getParent().resolve(name).toFile());
                }catch(Exception e){throw new IllegalStateException(e);}
            });
        }
        first=false;
    }
}
