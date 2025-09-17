from django.shortcuts import render
from django.contrib.auth import authenticate,login,logout
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate,login,logout
from django.contrib.auth.decorators import login_required
from dileep_techy.form import CustomUserForm
from django.contrib import messages
import os
import cv2
import torch
import numpy as np
from django.shortcuts import render, redirect
from django.conf import settings
from django.core.files import File
from torchvision import transforms
from .models import UploadedVideo
import subprocess
from django.core.cache import cache
from django.http import JsonResponse
from django.core.files.storage import default_storage
from PIL import Image
import torchvision.transforms as T
from django.http import HttpResponse, FileResponse
import io
from django.core.files.storage import FileSystemStorage
from .models import UserSubscription
from django.utils import timezone
from .models import UserProfile
from django.views.decorators.csrf import csrf_exempt
import razorpay
from PIL import Image, ImageDraw, ImageFont



def home(request):
    return render (request, 'home.html') 

def business(request):
    return render(request,'business.html')


def login_user(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, 'Login successful!')
            return redirect('home')  # Replace 'home' with your desired redirect URL
        else:
            messages.error(request, 'Incorrect username or password.')
    
    return render(request, 'login.html')    

def logout_view(request):
  if request.user.is_authenticated:
    logout(request)
    messages.success(request,"Loged out Successfully")
  return redirect("/")    


def register(request):
    form=CustomUserForm()
    if request.method=='POST':
        form=CustomUserForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request,"Registarion Success You can Login Now..!")
            return redirect('/login')
    return render(request,"register.html",{'form':form})


def logout_view(request):
  if request.user.is_authenticated:
    logout(request)
    messages.success(request,"Loged out Successfully")
  return redirect("/")


print("⏳ Loading RVM model...")
model = torch.hub.load("PeterL1n/RobustVideoMatting", "mobilenetv3").eval()
to_tensor = transforms.ToTensor()
@login_required(login_url='login')
def upload_and_process(request):
    # ------------------- Subscription Check -------------------
    user_subscription = None
    if request.user.is_authenticated:
        try:
            user_subscription = UserSubscription.objects.get(user=request.user)
        except UserSubscription.DoesNotExist:
            pass

    is_premium = user_subscription and user_subscription.is_active() and user_subscription.plan.name != "Free"

    # ------------------- Upload + Processing ------------------
    if request.method == "POST" and request.FILES.get("video"):
        video_file = request.FILES["video"]

        # Save input
        input_path = os.path.join(settings.MEDIA_ROOT, "videos", video_file.name)
        os.makedirs(os.path.dirname(input_path), exist_ok=True)
        with open(input_path, "wb+") as f:
            for chunk in video_file.chunks(): 
                f.write(chunk)

        # Custom background
        use_custom_bg = False
        bg_img = None
        if request.FILES.get("bg_image"):
            bg_file = request.FILES["bg_image"]
            bg_path = os.path.join(settings.MEDIA_ROOT, "backgrounds", bg_file.name)
            os.makedirs(os.path.dirname(bg_path), exist_ok=True)
            with open(bg_path, "wb+") as f:
                for chunk in bg_file.chunks():
                    f.write(chunk)
            bg_img = Image.open(bg_path).convert("RGB")
            use_custom_bg = True

        # Video Capture
        cap = cv2.VideoCapture(input_path)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        width  = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps    = cap.get(cv2.CAP_PROP_FPS) or 30
        duration = total_frames / fps if fps else 0

        if bg_img:
            bg_img = bg_img.resize((width, height))

        # ✅ Restrict free users
        if not is_premium and duration > 10:
            cap.release()
            return render(
                request,
                "upload_rvm.html",
                {"error": "Free plan supports only videos up to 10 seconds. Please upgrade to process longer videos."}
            )

        # Frames limit
        if not is_premium:
            max_frames = int(fps * 10)  # 10 sec demo
        else:
            max_frames = total_frames

        frames_dir = os.path.join(settings.MEDIA_ROOT, "frames_temp")
        os.makedirs(frames_dir, exist_ok=True)

        r1, r2, r3, r4 = [None]*4
        frame_count = 0

        while frame_count < max_frames:
            ret, frame = cap.read()
            if not ret: break
            frame_count += 1

            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            src = torch.from_numpy(np.array(img)).permute(2,0,1).unsqueeze(0).float() / 255.0

            with torch.no_grad():
                fgr, pha, r1, r2, r3, r4 = model(src, r1,r2,r3,r4,0.25)

            # refine matte
            pha = pha[0][0].cpu().numpy()
            pha = np.clip((pha - 0.02) * 1.5, 0, 1)
            pha = cv2.GaussianBlur(pha, (7,7), 0)
            kernel = np.ones((5,5), np.uint8)
            pha = cv2.morphologyEx((pha*255).astype(np.uint8), cv2.MORPH_CLOSE, kernel)
            kernel2 = np.ones((3,3), np.uint8)
            pha = cv2.dilate(pha, kernel2, iterations=1)
            pha = cv2.erode(pha, kernel2, iterations=1)
            pha = pha / 255.0

            # Foreground
            fgr = fgr[0].permute(1,2,0).cpu().numpy()
            fg_arr = (fgr*255).astype(np.uint8)

            # Background
            if use_custom_bg:
                bg_arr = np.array(bg_img).astype(np.uint8)
            else:
                bg_arr = np.full((height, width, 3), (0, 255, 0), dtype=np.uint8)

            # Alpha blend
            alpha = np.expand_dims(pha, axis=2)
            comp_arr = (fg_arr * alpha + bg_arr * (1 - alpha)).astype(np.uint8)
            comp = Image.fromarray(comp_arr)

            # Save frame
            frame_path = os.path.join(frames_dir, f"{frame_count:05d}.png")
            comp.save(frame_path, "PNG")

            cache.set("progress", int(frame_count/max_frames*80))

        cap.release()

        # Final output
        final_name = "processed_" + video_file.name.replace(".mp4", ".webm")
        final_path = os.path.abspath(os.path.join(settings.MEDIA_ROOT, "videos", final_name))
        ffmpeg_path = r"C:\ffmpeg\bin\ffmpeg.exe"
        frames_pattern = os.path.abspath(os.path.join(frames_dir, "%05d.png"))
        input_path_abs = os.path.abspath(input_path)

        cmd = [
            ffmpeg_path, "-y",
            "-framerate", str(fps),
            "-i", frames_pattern,
            "-i", input_path_abs,
            "-c:v", "libvpx-vp9",
            "-pix_fmt", "yuv420p",
            "-c:a", "libopus",
            "-map", "0:v:0",
            "-map", "1:a:0?",
            final_path
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as e:
            print("FFmpeg error:", e.stderr)
            raise

        # ✅ Extra formats only for premium
        converted_files = {}
        if is_premium:
            formats = {
                "mp4": ("libx264", "aac"),
                "avi": ("libxvid", "mp3"),
            }
            for ext, (vcodec, acodec) in formats.items():
                out_name = final_name.replace(".webm", f".{ext}")
                out_path = os.path.abspath(os.path.join(settings.MEDIA_ROOT, "videos", out_name))
                cmd_convert = [
                    ffmpeg_path, "-y",
                    "-i", final_path,
                    "-c:v", vcodec,
                    "-c:a", acodec,
                    out_path
                ]
                try:
                    subprocess.run(cmd_convert, check=True, capture_output=True, text=True)
                    converted_files[ext] = out_name
                except subprocess.CalledProcessError as e:
                    print(f"Error converting to {ext}:", e.stderr)

        cache.set("progress", 100)

        # cleanup
        for f in os.listdir(frames_dir):
            os.remove(os.path.join(frames_dir, f))
        os.rmdir(frames_dir)

        return render(
            request,
            "processed_video.html",
            {
                "filename": final_name,
                "converted_files": converted_files,
                "is_premium": is_premium
            }
        )

    return render(request, "upload_rvm.html")


def processed_video(request, filename):
    return render(request, "processed_video.html", {"filename": filename})

def get_progress(request):
    progress = cache.get("progress", 0)
    return JsonResponse({"progress": progress})


print("⏳ Loading RVM model...")
model = torch.hub.load("PeterL1n/RobustVideoMatting", "mobilenetv3").eval()

# Define image transform (normalize like model expects)
transform = transforms.Compose([
    transforms.ToTensor()
])



model = torch.hub.load("PeterL1n/RobustVideoMatting", "mobilenetv3").eval()

# Transform PIL image to tensor
transform = transforms.Compose([
    transforms.ToTensor()
])
def hex_to_rgb(value):
    """Convert hex string like '#00ff00' to (0,255,0)"""
    value = value.lstrip('#')
    lv = len(value)
    if lv == 6:
        return tuple(int(value[i:i+2], 16) for i in (0, 2, 4))
    elif lv == 3:
        return tuple(int(value[i]*2, 16) for i in range(3))
    else:
        raise ValueError("Invalid hex color")

@login_required(login_url='login')
def upload_image(request):
    if request.method == "POST" and request.FILES.get("photo"):
        photo = request.FILES["photo"]

        # Save input image
        input_path = os.path.join(settings.MEDIA_ROOT, photo.name)
        os.makedirs(os.path.dirname(input_path), exist_ok=True)
        with open(input_path, "wb+") as f:
            for chunk in photo.chunks():
                f.write(chunk)

        # Prepare output paths
        output_name_png = "output.png"
        output_path_png = os.path.join(settings.MEDIA_ROOT, output_name_png)
        output_name_jpg = "output.jpg"
        output_path_jpg = os.path.join(settings.MEDIA_ROOT, output_name_jpg)

        # Background option
        bg_option = request.POST.get("bg_option", "transparent")

        if bg_option == "color":
            bg_color_input = request.POST.get("bg_color", "#ffffff")
            try:
                if ',' in bg_color_input:
                    bg_bg = tuple(map(int, bg_color_input.split(",")))
                else:
                    bg_bg = hex_to_rgb(bg_color_input)
            except:
                bg_bg = (255, 255, 255)
            remove_bg_helper(input_path, output_path_png, bg_color=bg_bg)

        elif bg_option == "custom" and request.FILES.get("bg_image"):
            bg_image = request.FILES["bg_image"]
            bg_path = os.path.join(settings.MEDIA_ROOT, "bg_" + bg_image.name)
            with open(bg_path, "wb+") as f:
                for chunk in bg_image.chunks():
                    f.write(chunk)
            remove_bg_helper(input_path, output_path_png, bg_image_path=bg_path)

        else:
            # Transparent → use white
            remove_bg_helper(input_path, output_path_png, bg_color=(255, 255, 255))

        # Convert PNG to JPG
        try:
            img = Image.open(output_path_png)
            rgb_img = img.convert("RGB")  # JPG does not support transparency
            rgb_img.save(output_path_jpg, "JPEG")
        except Exception as e:
            print("Error converting PNG to JPG:", e)

        # Send both URLs to template
        context = {
            "output_url": settings.MEDIA_URL + output_name_png,      # PNG
            "output_url_jpg": settings.MEDIA_URL + output_name_jpg   # JPG
        }

        return render(request, "processed_image.html", context)

    return render(request, "upload_image.html")



def remove_bg_helper(image_path, output_path, bg_color=(255,255,255), bg_image_path=None, transparent=False, watermark_text="Dileep Techy"):
    # Load foreground image
    img = Image.open(image_path).convert("RGB")
    img_tensor = transform(img).unsqueeze(0)

    with torch.no_grad():
        fgr, pha, r1, r2, r3, r4 = model(img_tensor, None, None, None, None, 0.25)

    fgr = fgr[0].permute(1,2,0).cpu().numpy()
    pha = pha[0,0].cpu().numpy()

    h, w = pha.shape

    # Background
    if transparent:
        bg = np.zeros((h, w, 3), dtype=np.float32)
    elif bg_image_path:
        bg_img = Image.open(bg_image_path).convert("RGB").resize((w,h))
        bg = np.array(bg_img).astype(np.float32) / 255.0
    else:
        bg = np.ones((h, w, 3), dtype=np.float32) * np.array(bg_color) / 255.0

    # Composite
    comp = fgr * pha[:, :, np.newaxis] + bg * (1 - pha[:, :, np.newaxis])
    comp_img = Image.fromarray((comp * 255).astype(np.uint8))

    # Watermark
    draw = ImageDraw.Draw(comp_img)
    try:
        font = ImageFont.truetype("arial.ttf", size=int(min(w,h)/15))
    except:
        font = ImageFont.load_default()

    # Pillow 10+: use textbbox to get size
    bbox = draw.textbbox((0,0), watermark_text, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]

    text_x = (w - text_width) // 2
    text_y = (h - text_height) // 2

    # Semi-transparent watermark
    draw.text((text_x, text_y), watermark_text, fill=(255,255,255,128), font=font)

    # Save image
    comp_img.save(output_path)
    
def processed_image(request, filename):
    file_path = os.path.join(settings.MEDIA_ROOT, filename)
    if os.path.exists(file_path):
        return FileResponse(open(file_path, "rb"), content_type="image/png")
    return HttpResponse("File not found", status=404)





client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))

@login_required
@csrf_exempt
def upgrade_to_premium(request):
    amount = 49900  # ₹499 in paise

    try:
        # Create Razorpay order on page load
        receipt = f"premium_plan_{request.user.id}"
        razorpay_order = client.order.create(dict(
            amount=amount,
            currency="INR",
            receipt=receipt,
            payment_capture='1'
        ))
        order_id = razorpay_order['id']
    except Exception as e:
        order_id = None
        print("Razorpay order creation error:", e)

    context = {
        "amount": amount,
        "razorpay_key_id": settings.RAZORPAY_KEY_ID,
        "order_id": order_id
    }

    return render(request, "upgrade_to_premium.html", context)

def payment(request):
    if request.method == "POST":
        amount = int(request.POST.get("amount")) * 100  # in paise
        currency = "INR"
        receipt = "order_rcptid_11"

        # Create Razorpay Order
        razorpay_order = client.order.create(dict(amount=amount, currency=currency, receipt=receipt, payment_capture='1'))
        order_id = razorpay_order['id']

        context = {
            'order_id': order_id,
            'amount': amount,
            'razorpay_key_id': settings.RAZORPAY_KEY_ID
        }
        return render(request, 'payment.html', context)

    return render(request, 'payment_form.html')

def payment_success(request):
    return render(request, "payment_success.html")

def payment_cancel(request):
    return render(request, "payment_cancel.html")




