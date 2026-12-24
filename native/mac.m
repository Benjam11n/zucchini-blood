// The parts of macOS that Blood's UI toolkit does not cover: the menu bar item, notifications,
// file dialogs, opening at login, images and a few facts about the system.
// Everything runs on the main thread. Events wait in a queue, and a pipe wakes the app for them.
// The app's loop is Blood's, not Cocoa's, so each function has an autorelease pool of its own.
#import <AppKit/AppKit.h>
#import <ImageIO/ImageIO.h>
#import <ServiceManagement/ServiceManagement.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#import <UserNotifications/UserNotifications.h>
#include <stdatomic.h>
#include <unistd.h>

// Keep in step with `Signal` in native/desktop.blood.
enum { SIGNAL_OPEN = 1, SIGNAL_WIDGET, SIGNAL_SNOOZE, SIGNAL_QUIT, SIGNAL_WAKE, SIGNAL_THEME, SIGNAL_COLOR,
       SIGNAL_PERMISSION };

static int wake_pipe[2] = {-1, -1};

static void signal_app(uint8_t signal) {
    if (wake_pipe[1] >= 0) (void)write(wake_pipe[1], &signal, 1);
}

static NSString *text(const uint8_t *bytes, size_t length) {
    return [[NSString alloc] initWithBytes:bytes length:length encoding:NSUTF8StringEncoding] ?: @"";
}

/// Copies the text to `out` when it fits. Returns its length, or -1 when there is none.
static int32_t give(NSString *value, uint8_t *out, size_t room) {
    if (!value) return -1;
    NSData *data = [value dataUsingEncoding:NSUTF8StringEncoding];
    if (data.length <= room) memcpy(out, data.bytes, data.length);
    return (int32_t)data.length;
}

@interface ZucchiniDelegate : NSObject <UNUserNotificationCenterDelegate>
@end

@implementation ZucchiniDelegate
- (void)menuItem:(NSMenuItem *)item { signal_app((uint8_t)item.tag); }
- (void)woke:(NSNotification *)note { signal_app(SIGNAL_WAKE); }
- (void)themeChanged:(NSNotification *)note { signal_app(SIGNAL_THEME); }
- (void)colorChanged:(NSColorPanel *)panel { signal_app(SIGNAL_COLOR); }

/// A click on the icon in the Dock.
- (void)reopen:(NSAppleEventDescriptor *)event reply:(NSAppleEventDescriptor *)reply { signal_app(SIGNAL_OPEN); }

/// Quit in the Dock, or the end of the session.
- (void)quit:(NSAppleEventDescriptor *)event reply:(NSAppleEventDescriptor *)reply { signal_app(SIGNAL_QUIT); }

- (void)userNotificationCenter:(UNUserNotificationCenter *)center
       willPresentNotification:(UNNotification *)notification
         withCompletionHandler:(void (^)(UNNotificationPresentationOptions))done {
    done(UNNotificationPresentationOptionBanner | UNNotificationPresentationOptionSound);
}

- (void)userNotificationCenter:(UNUserNotificationCenter *)center
    didReceiveNotificationResponse:(UNNotificationResponse *)response
             withCompletionHandler:(void (^)(void))done {
    signal_app(SIGNAL_OPEN);
    done();
}
@end

static ZucchiniDelegate *delegate;
static NSStatusItem *status_item;
/// Whether the user answered the question about notifications, and whether macOS blocks them.
/// The system tells on another thread.
static atomic_bool notifications_asked, notifications_blocked;

/// Notifications need a bundle, which `blood test` and the development tool do not have.
static UNUserNotificationCenter *notifications(void) {
    return NSBundle.mainBundle.bundleIdentifier ? UNUserNotificationCenter.currentNotificationCenter : nil;
}

/// Asks whether notifications are blocked, and signals when the answer is a new one.
void zuc_check_notifications(void) {
    @autoreleasepool {
        if (!notifications_asked) return;
        [notifications() getNotificationSettingsWithCompletionHandler:^(UNNotificationSettings *settings) {
            bool blocked = settings.authorizationStatus < UNAuthorizationStatusAuthorized;
            if (atomic_exchange(&notifications_blocked, blocked) != blocked) signal_app(SIGNAL_PERMISSION);
        }];
    }
}

int32_t zuc_notifications_blocked(void) { return notifications_blocked ? 1 : 0; }

/// Opens the page of System Settings about this app's notifications.
void zuc_open_notification_settings(void) {
    @autoreleasepool {
        NSString *page = [@"x-apple.systempreferences:com.apple.Notifications-Settings.extension?id="
            stringByAppendingString:NSBundle.mainBundle.bundleIdentifier ?: @""];
        [NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:page]];
    }
}

/// Returns the end of the pipe to watch, or -1.
int32_t zuc_start(void) {
    @autoreleasepool {
        if (wake_pipe[0] >= 0) return wake_pipe[0];
        if (pipe(wake_pipe) != 0) return -1;
        delegate = [ZucchiniDelegate new];
        [NSWorkspace.sharedWorkspace.notificationCenter addObserver:delegate selector:@selector(woke:)
                                                               name:NSWorkspaceDidWakeNotification object:nil];
        NSString *theme_changed = @"AppleInterfaceThemeChangedNotification";
        [NSDistributedNotificationCenter.defaultCenter addObserver:delegate selector:@selector(themeChanged:)
                                                              name:theme_changed object:nil];
        [NSAppleEventManager.sharedAppleEventManager setEventHandler:delegate andSelector:@selector(reopen:reply:)
                                                       forEventClass:kCoreEventClass andEventID:kAEReopenApplication];
        UNUserNotificationCenter *center = notifications();
        center.delegate = delegate;
        [center requestAuthorizationWithOptions:UNAuthorizationOptionAlert | UNAuthorizationOptionSound
                              completionHandler:^(BOOL granted, NSError *error) {
            notifications_asked = true;
            zuc_check_notifications();
        }];
        return wake_pipe[0];
    }
}

/// Takes the next event off the queue. Only call it when the pipe has one.
int32_t zuc_signal(void) {
    uint8_t signal = 0;
    return read(wake_pipe[0], &signal, 1) == 1 ? signal : 0;
}

/// Brings another running copy of the app to the front. Returns 1 when there is one.
int32_t zuc_other_copy(void) {
    @autoreleasepool {
        NSString *identifier = NSBundle.mainBundle.bundleIdentifier;
        if (!identifier) return 0;
        for (NSRunningApplication *app in [NSRunningApplication runningApplicationsWithBundleIdentifier:identifier]) {
            if (app.processIdentifier == getpid()) continue;
            [app activateWithOptions:NSApplicationActivateAllWindows];
            return 1;
        }
        return 0;
    }
}

int32_t zuc_dark(void) {
    @autoreleasepool {
        NSString *style = [NSUserDefaults.standardUserDefaults stringForKey:@"AppleInterfaceStyle"];
        return [style isEqualToString:@"Dark"] ? 1 : 0;
    }
}

/// The folder with the fonts, images and migrations inside the bundle, or -1 without a bundle.
int32_t zuc_resources(uint8_t *out, size_t room) {
    @autoreleasepool {
        return give(NSBundle.mainBundle.bundleIdentifier ? NSBundle.mainBundle.resourcePath : nil, out, room);
    }
}

/// Brings the app to the front, with its windows out of the Dock.
void zuc_activate(void) {
    @autoreleasepool {
        for (NSWindow *window in NSApp.windows) if (window.miniaturized) [window deminiaturize:nil];
        [NSApp activateIgnoringOtherApps:YES];
    }
}

/// Lets the app quit when macOS or Command+Q asks, which the toolkit takes for closing the window.
/// Call it once a window is open: the system sets its own answers before.
void zuc_follow_quit(void) {
    @autoreleasepool {
        [NSAppleEventManager.sharedAppleEventManager setEventHandler:delegate andSelector:@selector(quit:reply:)
                                                       forEventClass:kCoreEventClass andEventID:kAEQuitApplication];
        for (NSMenuItem *item in NSApp.mainMenu.itemArray.firstObject.submenu.itemArray) {
            if (![item.keyEquivalent isEqualToString:@"q"]) continue;
            item.target = delegate;
            item.action = @selector(menuItem:);
            item.tag = SIGNAL_QUIT;
        }
    }
}

// MARK: Windows

/// The newest window with a title: one that was closed can stay around for a while.
static NSWindow *window_named(const uint8_t *title, size_t length) {
    NSString *name = text(title, length);
    NSWindow *newest = nil;
    for (NSWindow *window in NSApp.windows) {
        if ([window.title isEqualToString:name] && window.windowNumber > newest.windowNumber) newest = window;
    }
    return newest;
}

/// Shows the usual title bar over the content, which the toolkit hides.
void zuc_show_titlebar(const uint8_t *title, size_t length) {
    @autoreleasepool {
        NSWindow *window = window_named(title, length);
        window.titlebarAppearsTransparent = NO;
        window.titleVisibility = NSWindowTitleVisible;
    }
}

/// Cuts the corners of a window without a title bar.
void zuc_round_window(const uint8_t *title, size_t length, float radius) {
    @autoreleasepool {
        NSWindow *window = window_named(title, length);
        window.contentView.layer.cornerRadius = radius;
        window.contentView.layer.masksToBounds = YES;
        [window invalidateShadow];
    }
}

// MARK: Colors

void zuc_pick_color(int32_t color) {
    @autoreleasepool {
        NSColorPanel *panel = NSColorPanel.sharedColorPanel;
        panel.target = nil;
        panel.showsAlpha = NO;
        panel.color = [NSColor colorWithSRGBRed:((color >> 16) & 255) / 255.0 green:((color >> 8) & 255) / 255.0
                                           blue:(color & 255) / 255.0 alpha:1];
        panel.continuous = YES;
        panel.target = delegate;
        panel.action = @selector(colorChanged:);
        [panel makeKeyAndOrderFront:nil];
    }
}

/// The color in the color window, as 0xRRGGBB.
int32_t zuc_color(void) {
    @autoreleasepool {
        NSColor *color = [NSColorPanel.sharedColorPanel.color colorUsingColorSpace:NSColorSpace.sRGBColorSpace];
        int32_t rgb = 0;
        for (NSNumber *part in @[ @(color.redComponent), @(color.greenComponent), @(color.blueComponent) ]) {
            rgb = rgb << 8 | (int32_t)lround(MIN(MAX(part.doubleValue, 0), 1) * 255);
        }
        return rgb;
    }
}

// MARK: Menu bar

static void add_item(NSMenu *menu, NSString *title, int signal, BOOL enabled) {
    NSMenuItem *item = [[NSMenuItem alloc] initWithTitle:title action:@selector(menuItem:) keyEquivalent:@""];
    item.target = delegate;
    item.tag = signal;
    item.enabled = enabled;
    [menu addItem:item];
}

/// Shows the menu bar item, or removes it when `shown` is 0.
void zuc_tray(int32_t shown, int32_t snooze_minutes, int32_t can_snooze, const uint8_t *icon, size_t icon_length) {
    @autoreleasepool {
        if (!shown) {
            if (status_item) [NSStatusBar.systemStatusBar removeStatusItem:status_item];
            status_item = nil;
            return;
        }
        if (!status_item) {
            status_item = [NSStatusBar.systemStatusBar statusItemWithLength:NSSquareStatusItemLength];
            NSImage *image = [[NSImage alloc] initWithContentsOfFile:text(icon, icon_length)];
            image.size = NSMakeSize(18, 18);
            status_item.button.image = image;
            status_item.button.toolTip = @"Zucchini";
        }
        NSMenu *menu = [NSMenu new];
        menu.autoenablesItems = NO;
        add_item(menu, @"Open Zucchini", SIGNAL_OPEN, YES);
        add_item(menu, @"Show Focus Widget", SIGNAL_WIDGET, YES);
        [menu addItem:NSMenuItem.separatorItem];
        NSString *snooze = [NSString stringWithFormat:@"Snooze reminders for %d min", snooze_minutes];
        add_item(menu, snooze, SIGNAL_SNOOZE, can_snooze != 0);
        add_item(menu, @"Quit", SIGNAL_QUIT, YES);
        status_item.menu = menu;
    }
}

// MARK: Notifications

/// `picture` is the path of an image to attach, and may be empty.
void zuc_notify(const uint8_t *title, size_t title_length, const uint8_t *body, size_t body_length,
                const uint8_t *picture, size_t picture_length) {
    @autoreleasepool {
        UNMutableNotificationContent *content = [UNMutableNotificationContent new];
        content.title = text(title, title_length);
        content.body = text(body, body_length);
        content.sound = UNNotificationSound.defaultSound;
        if (picture_length) {
            // The system moves attachments away, so it gets a copy.
            NSURL *source = [NSURL fileURLWithPath:text(picture, picture_length)];
            NSString *name = [NSString stringWithFormat:@"%@-%@", NSUUID.UUID.UUIDString, source.lastPathComponent];
            NSURL *copy = [NSURL fileURLWithPath:[NSTemporaryDirectory() stringByAppendingPathComponent:name]];
            if ([NSFileManager.defaultManager copyItemAtURL:source toURL:copy error:nil]) {
                id attachment = [UNNotificationAttachment attachmentWithIdentifier:@"" URL:copy options:nil error:nil];
                if (attachment) content.attachments = @[ attachment ];
            }
        }
        UNNotificationRequest *request = [UNNotificationRequest requestWithIdentifier:NSUUID.UUID.UUIDString
                                                                              content:content trigger:nil];
        [notifications() addNotificationRequest:request withCompletionHandler:nil];
    }
}

// MARK: Files

static NSArray<UTType *> *databases(void) {
    NSMutableArray *types = [NSMutableArray new];
    for (NSString *extension in @[ @"db", @"sqlite", @"sqlite3" ]) {
        UTType *type = [UTType typeWithFilenameExtension:extension];
        if (type) [types addObject:type];
    }
    return types;
}

/// Each dialog gives the path the user chose, or -1 when they cancel.
int32_t zuc_choose_database(const uint8_t *title, size_t title_length, const uint8_t *button, size_t button_length,
                            uint8_t *out, size_t room) {
    @autoreleasepool {
        NSOpenPanel *panel = [NSOpenPanel openPanel];
        panel.message = text(title, title_length);
        panel.prompt = text(button, button_length);
        panel.allowedContentTypes = databases();
        return give([panel runModal] == NSModalResponseOK ? panel.URL.path : nil, out, room);
    }
}

int32_t zuc_choose_folder(const uint8_t *title, size_t title_length, const uint8_t *button, size_t button_length,
                          uint8_t *out, size_t room) {
    @autoreleasepool {
        NSOpenPanel *panel = [NSOpenPanel openPanel];
        panel.message = text(title, title_length);
        panel.prompt = text(button, button_length);
        panel.canChooseFiles = NO;
        panel.canChooseDirectories = YES;
        panel.canCreateDirectories = YES;
        return give([panel runModal] == NSModalResponseOK ? panel.URL.path : nil, out, room);
    }
}

int32_t zuc_save_database(const uint8_t *title, size_t title_length, const uint8_t *name, size_t name_length,
                          uint8_t *out, size_t room) {
    @autoreleasepool {
        NSSavePanel *panel = [NSSavePanel savePanel];
        panel.message = text(title, title_length);
        panel.nameFieldStringValue = text(name, name_length);
        panel.allowedContentTypes = databases();
        return give([panel runModal] == NSModalResponseOK ? panel.URL.path : nil, out, room);
    }
}

int32_t zuc_open_folder(const uint8_t *path, size_t length) {
    @autoreleasepool {
        return [NSWorkspace.sharedWorkspace openURL:[NSURL fileURLWithPath:text(path, length) isDirectory:YES]] ? 1 : 0;
    }
}

void zuc_alert(const uint8_t *title, size_t title_length, const uint8_t *body, size_t body_length) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        NSAlert *alert = [NSAlert new];
        alert.alertStyle = NSAlertStyleCritical;
        alert.messageText = text(title, title_length);
        alert.informativeText = text(body, body_length);
        [alert runModal];
    }
}

// MARK: Login

/// Returns 1 when the app now opens at login, or 0.
int32_t zuc_open_at_login(int32_t wanted) {
    @autoreleasepool {
        if (!NSBundle.mainBundle.bundleIdentifier) return 0;
        SMAppService *service = SMAppService.mainAppService;
        BOOL registered = service.status == SMAppServiceStatusEnabled;
        if (wanted && !registered) [service registerAndReturnError:nil];
        if (!wanted && registered) [service unregisterAndReturnError:nil];
        return service.status == SMAppServiceStatusEnabled ? 1 : 0;
    }
}

// MARK: Images

/// Draws an image file into `side` by `side` pixels of RGBA, cropped to a square. Returns 1 when it worked.
int32_t zuc_image(const uint8_t *path, size_t length, int32_t side, uint8_t *out, size_t room) {
    @autoreleasepool {
        size_t row = (size_t)side * 4;
        if (room < row * (size_t)side) return 0;
        NSURL *file = [NSURL fileURLWithPath:text(path, length)];
        CGImageSourceRef source = CGImageSourceCreateWithURL((__bridge CFURLRef)file, NULL);
        if (!source) return 0;
        CGImageRef image = CGImageSourceCreateImageAtIndex(source, 0, NULL);
        CFRelease(source);
        if (!image) return 0;
        CGColorSpaceRef space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        CGContextRef context = CGBitmapContextCreate(out, side, side, 8, row, space,
                                                     kCGImageAlphaPremultipliedLast | kCGBitmapByteOrder32Big);
        CGColorSpaceRelease(space);
        if (context) {
            CGFloat w = CGImageGetWidth(image), h = CGImageGetHeight(image);
            CGFloat scale = side / MIN(w, h);
            CGContextSetInterpolationQuality(context, kCGInterpolationHigh);
            CGContextClearRect(context, CGRectMake(0, 0, side, side));
            CGRect place = CGRectMake((side - w * scale) / 2, (side - h * scale) / 2, w * scale, h * scale);
            CGContextDrawImage(context, place, image);
            CGContextRelease(context);
            // The renderer wants colors that are not multiplied by their alpha.
            for (uint8_t *pixel = out, *end = out + row * side; pixel < end; pixel += 4) {
                uint8_t alpha = pixel[3];
                if (alpha == 0 || alpha == 255) continue;
                for (int i = 0; i < 3; i++) pixel[i] = (uint8_t)MIN(255, (pixel[i] * 255 + alpha / 2) / alpha);
            }
        }
        CGImageRelease(image);
        return context ? 1 : 0;
    }
}
