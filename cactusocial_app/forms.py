from django import forms
from PIL import Image
import io
from django.core.files.base import ContentFile
from .models import Profile

MAX_PICTURE_MB = 5

class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ['profile_picture', 'profile_picture_url', 'bio']
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 5, 'cols': 50, 'maxlength': 512}),
        }
    
    def clean_profile_picture(self):
        picture = self.cleaned_data.get('profile_picture')
        if picture:
            # check file size
            if picture.size > MAX_PICTURE_MB * 1024 * 1024:
                raise forms.ValidationError(f"Image file too large (max {MAX_PICTURE_MB}MB).")
            img = Image.open(picture)
            # resize() returns a new image with no format, so read it first
            image_format = img.format or "JPEG"
            img = img.resize((200, 200), Image.LANCZOS)
            if image_format == "JPEG" and img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            output = io.BytesIO()
            img.save(output, format=image_format, quality=85)
            output.seek(0)
            picture.file = ContentFile(output.read(), name=picture.name)
        return picture