from django.shortcuts import render


def home(request):
    if request.headers.get("HX-Request"):
        return render(request, "nucleo/_status.html")
    return render(request, "nucleo/home.html")
