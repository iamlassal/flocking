import java.awt.EventQueue;
import java.awt.image.BufferedImage;
import java.io.File;
import javax.imageio.ImageIO;
import org.nlogo.app.App;

/** Opens a fresh real GUI process and inspects automatic startup and setup. */
public class ConfigurationGuiCheck {
    public static void main(String[] args) throws Exception {
        try {
            App.main(new String[0]);
            EventQueue.invokeAndWait(() -> {
                try { App.app().open(args[0], false); }
                catch (Exception ex) { throw new RuntimeException(ex); }
            });
            // Commands join the GUI job queue after automatic startup.
            App.app().command("check-default-configuration");
            System.out.println("PASS fresh interactive startup: all 30 defaults match without manually calling startup.");
            System.out.println(App.app().report("configuration-values"));
            App.app().command("setup");
            if (!App.app().report("count boids = 100 and ticks = 0 and run-configuration = configuration-values").equals(Boolean.TRUE))
                throw new AssertionError("Fresh GUI setup failed");
            App.app().command("run-configuration-checks");
            if (!App.app().report("configuration-checks-completed?").equals(Boolean.TRUE))
                throw new AssertionError("GUI lifecycle checks did not complete");
            System.out.println("PASS interactive setup, repeat setup, restoration and raw-clear recovery; completion true.");
            App.app().command("display");
            Thread.sleep(1000); // Let monitor jobs repaint after the raw-clear tests.
            System.out.println("Final monitor values: " + App.app().report("(list ticks polarization directional-error connectivity consecutive-success-ticks run-outcome)"));
            EventQueue.invokeAndWait(() -> {
                try {
                    var frame = App.app().frame();
                    // Render Swing itself: compositor screen capture can return black.
                    var image = new BufferedImage(frame.getWidth(), frame.getHeight(), BufferedImage.TYPE_INT_RGB);
                    var graphics = image.createGraphics();
                    frame.paintAll(graphics);
                    graphics.dispose();
                    ImageIO.write(image, "png", new File(args[1]));
                } catch (Exception ex) { throw new RuntimeException(ex); }
            });
            System.out.println("PASS GUI screenshot saved: " + args[1]);
            System.exit(0);
        } catch (Throwable ex) {
            ex.printStackTrace();
            System.exit(1);
        }
    }
}
