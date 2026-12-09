class OwnedQuerysetMixin:
    owner_lookup = 'owner'

    def get_queryset(self):
        return super().get_queryset().filter(**{self.owner_lookup: self.request.user})

    def perform_create(self, serializer):
        if self.owner_lookup == 'owner':
            serializer.save(owner=self.request.user)
        else:
            serializer.save()
