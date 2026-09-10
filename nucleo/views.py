from django.db import OperationalError, connection
from django.http import JsonResponse
from django.shortcuts import render


def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except OperationalError:
        return JsonResponse({"status": "erro", "banco": "indisponivel"}, status=503)
    return JsonResponse({"status": "ok"})


def home(request):
    if request.headers.get("HX-Request"):
        return render(request, "nucleo/_status.html")
    return render(request, "nucleo/home.html")
