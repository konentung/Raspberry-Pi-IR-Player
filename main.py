#!/usr/bin/env python3
"""
音樂播放器 - 使用IR遙控器控制 (PWM 蜂鳴器版本)
功能：
1. 播放/暫停
2. 下一首 (循環播放 1-2-3-1-2-3...)
3. 上一首 (逆向循環 3-2-1-3-2-1...)
4. LCD顯示當前狀態
"""

import RPi.GPIO as GPIO
from time import time, sleep
import threading
import smbus2 as smbus

# ========== GPIO設定 ==========
IR_PIN = 18
BUZZER_PIN = 17           # 修改：PWM 蜂鳴器接腳
PWM_FREQ_DEFAULT = 440    # 新增：PWM 預設頻率
PWM_DUTY = 50             # 新增：PWM 占空比 (方波最大音量)

# ========== LCD I2C 設定與函數 ==========
LCD_ADDR = None
BLEN = None
BUS = smbus.SMBus(1)

def lcd_write_word(addr, data):
    """寫入位元組到 LCD"""
    global BLEN
    temp = data
    if BLEN == 1:
        temp |= 0x08
    else:
        temp &= 0xF7
    BUS.write_byte(addr, temp)

def lcd_send_command(comm):
    """發送命令到 LCD"""
    buf = comm & 0xF0
    buf |= 0x04
    lcd_write_word(LCD_ADDR, buf)
    sleep(0.002)
    buf &= 0xFB
    lcd_write_word(LCD_ADDR, buf)

    buf = (comm & 0x0F) << 4
    buf |= 0x04
    lcd_write_word(LCD_ADDR, buf)
    sleep(0.002)
    buf &= 0xFB
    lcd_write_word(LCD_ADDR, buf)

def lcd_send_data(data):
    """發送資料到 LCD"""
    buf = data & 0xF0
    buf |= 0x05
    lcd_write_word(LCD_ADDR, buf)
    sleep(0.002)
    buf &= 0xFB
    lcd_write_word(LCD_ADDR, buf)

    buf = (data & 0x0F) << 4
    buf |= 0x05
    lcd_write_word(LCD_ADDR, buf)
    sleep(0.002)
    buf &= 0xFB
    lcd_write_word(LCD_ADDR, buf)

def lcd_init(addr, bl):
    """初始化 LCD"""
    global LCD_ADDR, BLEN
    LCD_ADDR = addr
    BLEN = bl
    try:
        lcd_send_command(0x33)
        sleep(0.005)
        lcd_send_command(0x32)
        sleep(0.005)
        lcd_send_command(0x28)
        sleep(0.005)
        lcd_send_command(0x0C)
        sleep(0.005)
        lcd_send_command(0x01)
        BUS.write_byte(LCD_ADDR, 0x08)
        return True
    except:
        return False

def lcd_clear():
    """清除 LCD 顯示"""
    lcd_send_command(0x01)

def lcd_write(x, y, text):
    """在 LCD 指定位置寫入文字"""
    if x < 0:
        x = 0
    if x > 15:
        x = 15
    if y < 0:
        y = 0
    if y > 1:
        y = 1

    # LCD 行位址
    row_offsets = [0x00, 0x40, 0x14, 0x54]
    addr = 0x80 + row_offsets[y] + x
    lcd_send_command(addr)

    for char in text:
        lcd_send_data(ord(char))

# ========== IR按鈕代碼設定 ==========
KEY_PLAY_PAUSE = 0xffc23d  # 播放/暫停按鈕 (按鈕1)
KEY_NEXT = 0xff22dd         # 下一首按鈕 (按鈕2)
KEY_PREV = 0xff02fd         # 上一首按鈕 (按鈕3)

# ========== 音符頻率表 (Hz) ==========  # 新增
# 採用十二平均律，C4 = 中央 Do
NOTE_FREQ = {
    'REST': 0,
    'C4': 262, 'D4': 294, 'E4': 330, 'F4': 349,
    'G4': 392, 'A4': 440, 'B4': 494,
    'C5': 523, 'D5': 587, 'E5': 659, 'F5': 698,
    'G5': 784, 'A5': 880, 'B5': 988,
}

# ========== 樂譜資料 ==========  # 修改：從檔案改為音符序列
# 每首歌為 (音符名稱, 持續秒數) 的清單
SONGS = [
    # Song 1: 小星星 (Twinkle Twinkle Little Star)
    [
        ('C4', 0.4), ('C4', 0.4), ('G4', 0.4), ('G4', 0.4),
        ('A4', 0.4), ('A4', 0.4), ('G4', 0.8),
        ('F4', 0.4), ('F4', 0.4), ('E4', 0.4), ('E4', 0.4),
        ('D4', 0.4), ('D4', 0.4), ('C4', 0.8),
        ('G4', 0.4), ('G4', 0.4), ('F4', 0.4), ('F4', 0.4),
        ('E4', 0.4), ('E4', 0.4), ('D4', 0.8),
        ('G4', 0.4), ('G4', 0.4), ('F4', 0.4), ('F4', 0.4),
        ('E4', 0.4), ('E4', 0.4), ('D4', 0.8),
    ],
    # Song 2: 生日快樂 (Happy Birthday)
    [
        ('C4', 0.3), ('C4', 0.3), ('D4', 0.6), ('C4', 0.6),
        ('F4', 0.6), ('E4', 1.2),
        ('C4', 0.3), ('C4', 0.3), ('D4', 0.6), ('C4', 0.6),
        ('G4', 0.6), ('F4', 1.2),
        ('C4', 0.3), ('C4', 0.3), ('C5', 0.6), ('A4', 0.6),
        ('F4', 0.6), ('E4', 0.6), ('D4', 1.2),
        ('A4', 0.3), ('A4', 0.3), ('G4', 0.6), ('F4', 0.6),
        ('G4', 0.6), ('F4', 1.2),
    ],
    # Song 3: 倫敦鐵橋 (London Bridge)
    [
        ('G4', 0.4), ('A4', 0.2), ('G4', 0.2), ('F4', 0.4),
        ('E4', 0.4), ('F4', 0.4), ('G4', 0.8),
        ('D4', 0.4), ('E4', 0.4), ('F4', 0.8),
        ('E4', 0.4), ('F4', 0.4), ('G4', 0.8),
        ('G4', 0.4), ('A4', 0.2), ('G4', 0.2), ('F4', 0.4),
        ('E4', 0.4), ('F4', 0.4), ('G4', 0.8),
        ('D4', 0.4), ('G4', 0.4), ('E4', 0.4),
        ('C4', 0.8),
    ],
]

SONG_NAMES = [
    "Twinkle Star",
    "Happy Birth",
    "London Bridge",
]

# ========== 全域變數 ==========
current_index = 0
is_playing = False
is_paused = False
music_thread = None
stop_music_flag = False
pwm = None  # 新增：PWM 物件
pwm_active = False  # 新增：避免重複 start/stop 造成例外


# ========== IR接收函數 ==========
def binary_acquire(pin, duration):
    """快速採集數據"""
    t0 = time()
    results = []
    while (time() - t0) < duration:
        results.append(GPIO.input(pin))
    return results


def on_ir_receive(pin_no, bouncetime=150):
    """IR信號接收與解碼"""
    data = binary_acquire(pin_no, bouncetime / 1000.0)
    if len(data) < bouncetime:
        return None

    rate = len(data) / (bouncetime / 1000.0)
    pulses = []
    i_break = 0

    for i in range(1, len(data)):
        if (data[i] != data[i-1]) or (i == len(data) - 1):
            pulses.append((data[i-1], int((i - i_break) / rate * 1e6)))
            i_break = i

    outbin = ""
    for val, us in pulses:
        if val != 1:
            continue
        if outbin and us > 2000:
            break
        elif us < 1000:
            outbin += "0"
        elif 1000 < us < 2000:
            outbin += "1"

    try:
        return int(outbin, 2)
    except ValueError:
        return None


# ========== PWM 蜂鳴器控制 ==========  # 新增區塊
def buzzer_on(freq):
    """開啟蜂鳴器並設定頻率"""
    global pwm_active
    if freq <= 0:
        buzzer_off()
        return
    pwm.ChangeFrequency(freq)
    if not pwm_active:
        pwm.start(PWM_DUTY)
        pwm_active = True


def buzzer_off():
    """關閉蜂鳴器輸出"""
    global pwm_active
    if pwm_active:
        pwm.stop()
        pwm_active = False


# ========== 音樂播放函數 ==========
def play_music(index):
    """播放指定索引的樂譜 (PWM 蜂鳴器)"""  # 修改：改為 PWM 播放
    global is_playing, is_paused, stop_music_flag

    if not (0 <= index < len(SONGS)):
        print(f"Invalid music index: {index}")
        return

    song = SONGS[index]
    is_playing = True
    is_paused = False
    stop_music_flag = False

    print(f"Playing: {SONG_NAMES[index]} ({index + 1}/{len(SONGS)})")
    update_lcd(f"Playing:{SONG_NAMES[index][:8]}", f"Song {index + 1}/{len(SONGS)}")

    try:
        for note, duration in song:
            if stop_music_flag:
                break

            freq = NOTE_FREQ.get(note, 0)
            if freq > 0:
                buzzer_on(freq)
            else:
                buzzer_off()

            # 以小步長計時，讓 stop/pause 能即時反應
            elapsed = 0.0
            step = 0.02
            while elapsed < duration:
                if stop_music_flag:
                    break
                # 暫停時關閉蜂鳴並等待
                if is_paused:
                    buzzer_off()
                    while is_paused and not stop_music_flag:
                        sleep(0.05)
                    if stop_music_flag:
                        break
                    # 暫停結束 - 恢復目前音符
                    if freq > 0:
                        buzzer_on(freq)
                sleep(step)
                elapsed += step

            # 音符之間短暫間隔，避免相鄰同音黏在一起
            buzzer_off()
            sleep(0.03)

        if not stop_music_flag:
            print("Song finished")
            update_lcd("Finished", f"Song {index + 1}")

    except Exception as e:
        print(f"Error playing music: {e}")
        update_lcd("Error", "Playing")
    finally:
        buzzer_off()
        if not stop_music_flag:
            is_playing = False
            is_paused = False


def stop_current_music():
    """停止當前播放的音樂"""
    global stop_music_flag, is_playing, is_paused

    stop_music_flag = True
    buzzer_off()  # 修改：改用 PWM 關閉
    is_playing = False
    is_paused = False

    # 等待播放執行緒結束，避免下一首與舊執行緒搶 PWM
    global music_thread
    if music_thread is not None and music_thread.is_alive():
        music_thread.join(timeout=0.5)


def toggle_pause():
    """暫停/繼續播放"""
    global is_paused

    if is_playing:
        if is_paused:
            is_paused = False
            print(f"Resumed: {SONG_NAMES[current_index]}")
            update_lcd(f"Playing:{SONG_NAMES[current_index][:8]}",
                       f"Song {current_index + 1}/{len(SONGS)}")
        else:
            is_paused = True
            buzzer_off()  # 修改：暫停時立即停止輸出
            print(f"Paused: {SONG_NAMES[current_index]}")
            update_lcd(f"Paused:{SONG_NAMES[current_index][:9]}",
                       f"Song {current_index + 1}/{len(SONGS)}")


def play_next():
    """播放下一首 (循環: 1-2-3-1-2-3...)"""
    global current_index, music_thread

    stop_current_music()
    current_index = (current_index + 1) % len(SONGS)

    music_thread = threading.Thread(target=play_music, args=(current_index,))
    music_thread.daemon = True
    music_thread.start()


def play_prev():
    """播放上一首 (逆向循環: 3-2-1-3-2-1...)"""
    global current_index, music_thread

    stop_current_music()
    current_index = (current_index - 1) % len(SONGS)

    music_thread = threading.Thread(target=play_music, args=(current_index,))
    music_thread.daemon = True
    music_thread.start()


def start_playing():
    """開始播放第一首歌"""
    global current_index, music_thread

    if not is_playing:
        current_index = 0
        music_thread = threading.Thread(target=play_music, args=(current_index,))
        music_thread.daemon = True
        music_thread.start()


# ========== LCD顯示函數 ==========
def update_lcd(line1, line2):
    """更新LCD顯示"""
    try:
        lcd_clear()
        lcd_write(0, 0, line1[:16])  # LCD每行最多16字元
        lcd_write(0, 1, line2[:16])
    except Exception as e:
        print(f"LCD Error: {e}")


# ========== 初始化設定 ==========
def setup():
    """初始化GPIO、LCD與PWM"""  # 修改：移除 Pygame
    global pwm
    print("Initializing Music Player...")

    # GPIO設定
    GPIO.setmode(GPIO.BCM)
    GPIO.setwarnings(False)
    GPIO.setup(IR_PIN, GPIO.IN)
    GPIO.setup(BUZZER_PIN, GPIO.OUT)        # 新增
    GPIO.output(BUZZER_PIN, GPIO.LOW)       # 新增

    # PWM 初始化  # 新增
    pwm = GPIO.PWM(BUZZER_PIN, PWM_FREQ_DEFAULT)

    # LCD初始化
    try:
        if lcd_init(0x27, 1):
            print("LCD initialized successfully")
            update_lcd("Music Player", "Ready...")
        else:
            print("LCD initialization failed")
    except Exception as e:
        print(f"LCD Error: {e}")

    print("Setup complete!")
    print(f"Buzzer on GPIO{BUZZER_PIN} (PWM)")
    print("\nIR Button Codes (Please confirm and update):")
    print(f"  PLAY/PAUSE: {hex(KEY_PLAY_PAUSE)}")
    print(f"  NEXT: {hex(KEY_NEXT)}")
    print(f"  PREV: {hex(KEY_PREV)}")
    print("\nControls:")
    print("  - Press PLAY/PAUSE to toggle play/pause")
    print("  - Press NEXT for next song (1-2-3-1-2-3...)")
    print("  - Press PREV for previous song (3-2-1-3-2-1...)")


def destroy():
    """清理資源"""
    print("\nCleaning up...")
    stop_current_music()
    try:
        if pwm is not None:
            pwm.stop()  # 修改：取代 pygame.mixer.quit()
    except Exception:
        pass
    GPIO.cleanup()
    print("Goodbye!")


# ========== 主程式 ==========
def main():
    setup()

    try:
        print("\nStarting IR Listener...")
        print("Waiting for IR signal...\n")

        while True:
            GPIO.wait_for_edge(IR_PIN, GPIO.FALLING)
            code = on_ir_receive(IR_PIN)

            if code == KEY_PLAY_PAUSE:
                print(f"[IR] PLAY/PAUSE pressed (code: {hex(code)})")

                if not is_playing and not is_paused:
                    start_playing()
                else:
                    toggle_pause()

            elif code == KEY_NEXT:
                print(f"[IR] NEXT pressed (code: {hex(code)})")
                play_next()

            elif code == KEY_PREV:
                print(f"[IR] PREV pressed (code: {hex(code)})")
                play_prev()

            elif code:
                print(f"[IR] Unknown button: {hex(code)}")
                print("    (Please note this code if you want to use this button)")

            # 短暫延遲避免重複觸發
            sleep(0.3)

    except KeyboardInterrupt:
        print("\nCtrl-C pressed!")
    except RuntimeError:
        pass
    except Exception as e:
        print(f"\nError: {e}")
    finally:
        destroy()


if __name__ == "__main__":
    main()
